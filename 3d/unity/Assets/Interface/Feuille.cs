using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Une case d'une rangée : une icône, un libellé (il prend la place qui reste), une valeur calée à droite, une jauge ou un petit bouton ; ou une avance, un trait
    // au pied de la rangée qui ne prend la place de rien.
    public sealed class Case
    {
        internal enum Matiere { Icone, Texte, Jauge, Bouton, Avance }
        internal Matiere De; internal string Contenu; internal float Largeur; internal Ton Ton; internal TextAnchor Place = TextAnchor.MiddleLeft; internal int Taille = Pieces.CORPS; internal float Part; internal Geste Geste; internal bool Serif, Plie, Eteinte, Cede; internal Color? Teinte; internal float Cote; internal Texture Armes;
        public static Case Icone(string chemin, float cote = Pieces.ICONE, Color? teinte = null) => new Case { De = Matiere.Icone, Contenu = chemin, Largeur = cote, Teinte = teinte };
        // La même, pâlie : ce qu'elle désigne ne se peut pas.
        public Case Eteindre(bool oui = true) { Eteinte = oui; return this; }
        // La même, large de tant : une colonne qui se règle sur ses voisines.
        public Case Large(float largeur) { Largeur = largeur; return this; }
        // Le libellé de sa rangée passe d'abord : trop longue, c'est elle qui se coupe, mais elle garde toujours le tiers de ce qu'ils se partagent.
        public Case Cedant() { Cede = true; return this; }
        // L'écu d'un pays (`Blasons`), large de tant.
        public static Case Ecu(Texture armes, float largeur) => new Case { De = Matiere.Icone, Armes = armes, Largeur = largeur };
        public static Case Libelle(string texte, Ton ton = Ton.Normal, int taille = Pieces.CORPS, bool serif = false) => new Case { De = Matiere.Texte, Contenu = texte, Ton = ton, Taille = taille, Serif = serif, Largeur = 0 };
        // Sans largeur donnée, la case prend celle de son texte.
        public static Case Valeur(string texte, Ton ton = Ton.Normal, float largeur = -1, int taille = Pieces.CORPS) => new Case { De = Matiere.Texte, Contenu = texte ?? "", Ton = ton, Taille = taille, Largeur = largeur, Place = TextAnchor.MiddleRight };
        // `part` : ce qui est rempli, de 0 à 1.
        public static Case Jauge(float part, float largeur, Ton ton = Ton.Normal) => new Case { De = Matiere.Jauge, Part = part, Largeur = largeur, Ton = ton };
        public static Case Bouton(Geste geste, float largeur = 26, float cote = 14) => new Case { De = Matiere.Bouton, Geste = geste, Largeur = largeur, Cote = cote };
        public static Case Avance(float part, Ton ton = Ton.Normal) => new Case { De = Matiere.Avance, Part = part, Ton = ton };
    }

    // Une carte d'une grille : une icône, un nom, un état, et une jauge quand quelque chose avance. `Court` : ce qui s'écrit quand l'état ne tient pas sur la carte ; sans lui, l'état se coupe.
    public sealed class Carte { public Geste Geste; public string Etat, Court; public Ton Ton = Ton.Sourd; public float? Part; }

    // Une page du cabinet. Ses pièces se posent de haut en bas, d'une ouverture (`Commencer`) à une fermeture (`Finir`) ; chacune reprend l'objet
    // qui tenait son rang au passage d'avant. Le survol et un clic en cours tiennent donc pendant que le monde change les valeurs, et une page
    // s'écrit comme une liste de lignes, sans garder une seule référence à l'écran.
    public sealed class Feuille
    {
        public readonly RectTransform Cadre; public readonly float Largeur;
        const float ENTRE = 7, RETRAIT = 6;
        float y; int zebre;
        readonly Pile<Rang> rangs; readonly Pile<Titre> titres; readonly Pile<Mesuree> mesures; readonly Pile<Text> notes; readonly Pile<BoutonIcone> boutons; readonly Pile<CarteDePage> cartes; readonly Pile<Glissiere> glissieres; readonly Pile<ChoixDePage> choix; readonly Text mesure;
        readonly HashSet<RectTransform> apart = new HashSet<RectTransform>(), posees = new HashSet<RectTransform>();

        public Feuille(RectTransform cadre, float largeur)
        {
            Cadre = cadre; Largeur = largeur; mesure = Pieces.Ecrire(cadre, "Mesure", "", 0, 0, 0, 0); mesure.enabled = false;
            rangs = new Pile<Rang>(() => new Rang(cadre), r => r.Cadre); titres = new Pile<Titre>(() => new Titre(cadre, largeur), t => t.Cadre); mesures = new Pile<Mesuree>(() => new Mesuree(cadre, largeur), m => m.Cadre);
            notes = new Pile<Text>(() => { var t = Pieces.Ecrire(cadre, "Note", "", RETRAIT, 0, largeur - 2 * RETRAIT, 18, 13, Ton.Sourd, TextAnchor.UpperLeft); t.horizontalOverflow = HorizontalWrapMode.Wrap; return t; }, t => t.rectTransform);
            boutons = new Pile<BoutonIcone>(() => new BoutonIcone(cadre, Pieces.BOUTON + 6, Pieces.BOUTON, 22), b => b.Cadre); cartes = new Pile<CarteDePage>(() => new CarteDePage(cadre), c => c.Bouton.Cadre); glissieres = new Pile<Glissiere>(() => new Glissiere(cadre, largeur), g => g.Cadre); choix = new Pile<ChoixDePage>(() => new ChoixDePage(cadre), c => c.Bouton.Cadre);
        }

        public float Hauteur => y;
        public void Commencer(float haut = 0) { y = haut; zebre = 0; rangs.Commencer(); titres.Commencer(); mesures.Commencer(); notes.Commencer(); boutons.Commencer(); cartes.Commencer(); glissieres.Commencer(); choix.Commencer(); posees.Clear(); }
        // Cache ce que ce passage n'a pas repris, et rend la hauteur de la page.
        public float Finir(float bas = 0)
        {
            rangs.Finir(); titres.Finir(); mesures.Finir(); notes.Finir(); boutons.Finir(); cartes.Finir(); glissieres.Finir(); choix.Finir(); foreach (var c in apart) if (!posees.Contains(c) && c.gameObject.activeSelf) c.gameObject.SetActive(false); y += bas; Cadre.sizeDelta = new Vector2(Cadre.sizeDelta.x, y); return y;
        }

        public void Espace(float hauteur) { y += hauteur; }

        // Une pièce qu'une seule page emploie : cette page la bâtit une fois dans `Cadre` et la garde ; elle se pose ici, haute de tant, et se cache dès qu'un passage ne la pose plus.
        public void Piece(RectTransform cadre, float hauteur, float apres = 4) { apart.Add(cadre); posees.Add(cadre); if (!cadre.gameObject.activeSelf) cadre.gameObject.SetActive(true); Poser(cadre, 0); y += hauteur + apres; zebre = 0; }

        // Le titre d'une partie, un filet, et à droite ce que ses valeurs mesurent.
        public void Section(string titre, string droite = null, Bulle bulle = null)
        {
            y += y > 0 ? 8 : 2; var t = titres.Prendre(); t.Ecrire(titre, droite, bulle); Poser(t.Cadre, 0); y += 22; zebre = 0;
        }

        public void Rangee(string nom, Bulle bulle, Action clic, params Case[] cases) => Rangee(nom, Pieces.LIGNE, bulle, clic, false, cases);
        public void Rangee(string nom, float hauteur, Bulle bulle, Action clic, bool choisie, params Case[] cases)
        {
            var r = rangs.Prendre(); Poser(r.Cadre, 0); r.Ecrire(nom, Largeur, hauteur, bulle, clic, choisie, zebre++ % 2 == 1, cases); y += hauteur;
        }

        // Une nouvelle : son icône, ce qui s'est passé, sa date. Un texte trop long pour une ligne en prend d'autres : une nouvelle se lit entière.
        public void Nouvelle(string nom, string icone, string dit, string date, Bulle bulle, Action clic)
        {
            const int corps = 13; float jour = Pieces.Mesurer(mesure, date, Pieces.PETIT), large = Largeur - 2 * RETRAIT - 2 * ENTRE - Pieces.ICONE - jour; bool plie = Pieces.Mesurer(mesure, dit, corps) > large; var libelle = Case.Libelle(dit, Ton.Normal, corps); libelle.Plie = plie;
            Rangee(nom, plie ? Pieces.Hauteur(mesure, dit, large, corps) + 2 : Pieces.LIGNE, bulle, clic, false, Case.Icone(icone), libelle, Case.Valeur(date, Ton.Sourd, jour, Pieces.PETIT));
        }

        // Une ligne : son icône, ce qu'elle nomme, sa valeur.
        public void Ligne(string icone, string libelle, string valeur, Ton ton = Ton.Normal, Bulle bulle = null, Action clic = null)
        {
            if (icone == null) Rangee(libelle, bulle, clic, Case.Libelle(libelle), Case.Valeur(valeur, ton).Cedant()); else Rangee(libelle, bulle, clic, Case.Icone(icone), Case.Libelle(libelle), Case.Valeur(valeur, ton).Cedant());
        }
        // Une ligne et sa jauge, à droite de ce qu'elle nomme.
        public void Jauge(string icone, string libelle, float part, string valeur, Ton ton = Ton.Normal, Bulle bulle = null, Action clic = null, float largeurDeLaValeur = 58, float largeurDeLaJauge = 66)
        {
            if (icone == null) Rangee(libelle, bulle, clic, Case.Libelle(libelle), Case.Jauge(part, largeurDeLaJauge, ton), Case.Valeur(valeur, ton, largeurDeLaValeur));
            else Rangee(libelle, bulle, clic, Case.Icone(icone), Case.Libelle(libelle), Case.Jauge(part, largeurDeLaJauge, ton), Case.Valeur(valeur, ton, largeurDeLaValeur));
        }

        // La valeur principale d'une page : une grande icône, ou l'écu d'un pays, un grand nombre, sa variation, et une jauge quand elle a une limite. `ton` est celui de la variation,
        // `deLaValeur` celui du nombre.
        public void Mesure(string nom, string icone, string valeur, string variation = null, Ton ton = Ton.Sourd, float? part = null, Bulle bulle = null, Texture armes = null, Ton deLaValeur = Ton.Titre)
        {
            var m = mesures.Prendre(); Poser(m.Cadre, 0); m.Ecrire(nom, icone, valeur, variation, ton, part, bulle, armes, deLaValeur); y += part == null ? 40 : 46; zebre = 0;
        }

        // La largeur que prend un texte dans une rangée : les cases de plusieurs rangées s'alignent sur la plus large.
        public float Mesurer(string texte) => Pieces.Mesurer(mesure, texte);

        // Quelques mots, quand une ligne ne suffit pas : une absence, un avis. Jamais un mode d'emploi.
        public void Note(string texte, Ton ton = Ton.Sourd)
        {
            var t = notes.Prendre(); t.color = Pieces.Couleur(ton); if (t.text != texte) t.text = texte; float h = Mathf.Ceil(t.preferredHeight) + 2; t.rectTransform.sizeDelta = new Vector2(Largeur - 2 * RETRAIT, h); t.rectTransform.anchoredPosition = new Vector2(RETRAIT, -y - 3); y += h + 6; zebre = 0;
        }

        // Des boutons côte à côte, à la ligne quand la largeur manque : l'icône seule, ou avec son libellé.
        public void Gestes(params Geste[] gestes)
        {
            float x = RETRAIT; y += 4;
            foreach (var g in gestes)
            {
                if (g == null) continue; var b = boutons.Prendre(); float l = Mathf.Min(BoutonIcone.Largeur(g, 22, mesure), Largeur - 2 * RETRAIT); if (x > RETRAIT && x + l > Largeur - RETRAIT) { x = RETRAIT; y += Pieces.BOUTON + 4; }
                b.Cadre.sizeDelta = new Vector2(l, Pieces.BOUTON); b.Placer(x, y).Regler(g); x += l + 4;
            }
            y += Pieces.BOUTON + 6; zebre = 0;
        }

        // Une réponse à donner, sur toute la largeur : ce qu'elle est à gauche, ce qu'elle change à droite.
        public void Choix(Geste geste, params Case[] change)
        {
            const float hauteur = 40; var c = choix.Prendre(); c.Bouton.Placer(0, y + 2); c.Ecrire(geste, Largeur, hauteur, change); y += hauteur + 6; zebre = 0;
        }

        // Des cartes en colonnes égales : les bâtiments d'une province, les choses à bâtir.
        public void Cartes(IReadOnlyList<Carte> donnees, int colonnes = 4)
        {
            const float hauteur = 74, ecart = 4; float l = (Largeur - (colonnes - 1) * ecart) / colonnes; y += 2;
            for (int i = 0; i < donnees.Count; i++) { var c = cartes.Prendre(); c.Bouton.Placer(i % colonnes * (l + ecart), y + i / colonnes * (hauteur + ecart)); c.Ecrire(donnees[i], l, hauteur); }
            y += (donnees.Count + colonnes - 1) / colonnes * (hauteur + ecart) + 2; zebre = 0;
        }

        // Une quantité que le joueur choisit : la glissière, et ce qu'elle dit. `regler` reçoit chaque nouvelle valeur.
        public void Quantite(string nom, string icone, float valeur, float maximum, Func<float, string> dire, Action<float> regler, Bulle bulle, bool libre = true)
        {
            var g = glissieres.Prendre(); Poser(g.Cadre, 0); g.Ecrire(nom, icone, valeur, maximum, dire, regler, bulle, libre); y += 28; zebre = 0;
        }

        // Un pas rond, à la mesure de ce qu'on partage, pour qu'une glissière ne donne pas des kilos au hasard.
        public static float Pas(float v, float maximum) { if (v >= maximum) return maximum; float pas = Mathf.Pow(10, Mathf.Max(0, Mathf.Floor(Mathf.Log10(Mathf.Max(1, maximum))) - 2)); return Mathf.Round(v / pas) * pas; }

        void Poser(RectTransform cadre, float x) => cadre.anchoredPosition = new Vector2(x, -y);

        // Les objets d'une sorte, repris dans l'ordre où la page les demande.
        sealed class Pile<T> where T : class
        {
            readonly List<T> tous = new List<T>(); readonly Func<T> creer; readonly Func<T, RectTransform> cadre; int pris;
            internal Pile(Func<T> creer, Func<T, RectTransform> cadre) { this.creer = creer; this.cadre = cadre; }
            internal void Commencer() => pris = 0;
            internal T Prendre() { if (pris == tous.Count) tous.Add(creer()); var t = tous[pris++]; var c = cadre(t).gameObject; if (!c.activeSelf) c.SetActive(true); return t; }
            internal void Finir() { for (int i = pris; i < tous.Count; i++) { var c = cadre(tous[i]).gameObject; if (c.activeSelf) c.SetActive(false); } }
        }

        sealed class Titre
        {
            internal readonly RectTransform Cadre; readonly Text titre, droite; readonly Image filet, surface; readonly Infobulle bulle; readonly float largeur;
            internal Titre(Transform parent, float largeur)
            {
                this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Section", 0, 0, largeur, 20); surface = Cadre.gameObject.AddComponent<Image>(); surface.color = Color.clear; bulle = Cadre.gameObject.AddComponent<Infobulle>();
                titre = Pieces.Ecrire(Cadre, "Titre", "", 0, 0, 0, 20, Pieces.CORPS, Ton.Section, serif: true); filet = Pieces.Filet(Cadre, 0, 11, 0); droite = Pieces.Ecrire(Cadre, "Mesure", "", largeur - 4, 0, 0, 20, Pieces.PETIT, Ton.Sourd, TextAnchor.MiddleRight);
            }
            internal void Ecrire(string nom, string aDroite, Bulle contenu)
            {
                Cadre.name = nom; if (titre.text != nom) titre.text = nom; if (droite.text != (aDroite ?? "")) droite.text = aDroite ?? ""; bulle.contenu = contenu; surface.raycastTarget = contenu != null;
                float fin = largeur - 4 - (string.IsNullOrEmpty(aDroite) ? 0 : Mathf.Ceil(droite.preferredWidth) + 8), debut = Mathf.Ceil(titre.preferredWidth) + 10; filet.rectTransform.anchoredPosition = new Vector2(debut, -11); filet.rectTransform.sizeDelta = new Vector2(Mathf.Max(0, fin - debut), 1);
            }
        }

        sealed class Rang
        {
            // Ce que prennent ses cases fixes.
            internal float Prise { get; private set; }
            internal readonly RectTransform Cadre; readonly Image fond; readonly Button bouton; readonly Infobulle bulle; Action clic;
            readonly List<RawImage> icones = new List<RawImage>(); readonly List<string> chemins = new List<string>(); readonly List<Text> textes = new List<Text>(); readonly List<(Image rail, Image plein)> jauges = new List<(Image, Image)>(); readonly List<BoutonIcone> boutons = new List<BoutonIcone>(); Image avance;
            internal Rang(Transform parent)
            {
                Cadre = SocleInterface.Cadre(parent, "Rangée", 0, 0, 0, Pieces.LIGNE); fond = Cadre.gameObject.AddComponent<Image>(); fond.color = Color.white; bulle = Cadre.gameObject.AddComponent<Infobulle>();
                bouton = Cadre.gameObject.AddComponent<Button>(); bouton.targetGraphic = fond; bouton.navigation = new Navigation { mode = Navigation.Mode.None }; bouton.onClick.AddListener(() => clic?.Invoke());
            }
            internal void Ecrire(string nom, float largeur, float hauteur, Bulle contenu, Action agir, bool choisie, bool paire, Case[] cases)
            {
                if (agir != null && contenu == null) throw new ArgumentException("rangée cliquable sans infobulle : " + nom); Cadre.name = nom; Cadre.sizeDelta = new Vector2(largeur, hauteur); bulle.contenu = contenu; clic = agir; fond.raycastTarget = contenu != null || agir != null;
                var nu = choisie ? SocleInterface.Voile(.30f) : new Color(1, 1, 1, paire ? .010f : 0f); var survol = agir != null || contenu != null ? SocleInterface.Voile(agir != null ? .22f : .10f) : nu;
                bouton.interactable = agir != null; bouton.colors = new ColorBlock { normalColor = nu, highlightedColor = survol, pressedColor = SocleInterface.Voile(.36f), selectedColor = survol, disabledColor = nu, colorMultiplier = 1, fadeDuration = 0 };
                Avancer(largeur, hauteur, Array.Find(cases, c => c.De == Case.Matiere.Avance)); cases = Array.FindAll(cases, c => c.De != Case.Matiere.Avance);
                int i = 0, t = 0, j = 0, b = 0; float fixe = 0, reste; int n = cases.Length;
                // Les largeurs d'abord : ce que les cases fixes laissent va aux libellés, à parts égales.
                var larges = new float[n]; int libres = 0, cede = -1; Text libelle = null;
                for (int k = 0; k < n; k++)
                {
                    var c = cases[k]; if (c.De == Case.Matiere.Texte) { var x = Texte(t++); x.font = SocleInterface.Police(c.Serif); x.fontSize = c.Taille; x.color = Pieces.Couleur(choisie && c.Ton == Ton.Sourd ? Ton.Normal : c.Ton); x.alignment = c.Place; if (x.text != c.Contenu) x.text = c.Contenu; larges[k] = c.Largeur < 0 ? Mathf.Ceil(x.preferredWidth) : c.Largeur; if (c.Cede) cede = k; if (c.Largeur == 0) { libres++; if (libelle == null) libelle = x; } }
                    else larges[k] = c.Largeur; fixe += larges[k];
                }
                if (cede >= 0 && libelle != null) { float ensemble = largeur - 2 * RETRAIT - (n - 1) * ENTRE - fixe + larges[cede], tenue = Mathf.Min(larges[cede], Mathf.Max(ensemble - Mathf.Ceil(libelle.preferredWidth), ensemble / 3)); fixe += tenue - larges[cede]; larges[cede] = tenue; }
                Prise = fixe + n * ENTRE; reste = Mathf.Max(0, largeur - 2 * RETRAIT - (n - 1) * ENTRE - fixe) / Mathf.Max(1, libres); float ici = RETRAIT; t = 0;
                for (int k = 0; k < n; k++)
                {
                    var c = cases[k]; float l = c.De == Case.Matiere.Texte && c.Largeur == 0 ? reste : larges[k];
                    if (c.De == Case.Matiere.Texte) { var x = textes[t++]; x.horizontalOverflow = c.Plie ? HorizontalWrapMode.Wrap : HorizontalWrapMode.Overflow; if (c.Contenu.Length > 0 && !c.Plie) Pieces.Couper(x, c.Contenu, l + .5f); x.rectTransform.anchoredPosition = new Vector2(ici, 0); x.rectTransform.sizeDelta = new Vector2(l, hauteur); }
                    else if (c.De == Case.Matiere.Icone) { var x = Icone(i); float haut = c.Armes != null ? l * Blasons.PROPORTION : l; if (c.Armes != null) { chemins[i] = null; x.texture = c.Armes; } else if (chemins[i] != c.Contenu) { chemins[i] = c.Contenu; x.texture = SocleInterface.Planche(c.Contenu); } x.color = c.Teinte ?? new Color(1, 1, 1, c.Eteinte ? BoutonIcone.ETEINTE : 1); Cerner(x, c.Teinte != null); i++; x.rectTransform.anchoredPosition = new Vector2(ici, -(hauteur - haut) / 2); x.rectTransform.sizeDelta = new Vector2(l, haut); }
                    else if (c.De == Case.Matiere.Jauge) { var (rail, plein) = Rail(j++); rail.rectTransform.anchoredPosition = new Vector2(ici, -(hauteur - 7) / 2); rail.rectTransform.sizeDelta = new Vector2(l, 7); Remplir(plein, l, c.Part, c.Ton); }
                    else { var x = Bouton(b++); x.Cote = c.Cote; x.Cadre.sizeDelta = new Vector2(l, Mathf.Min(c.Cote + 10, hauteur - 2)); x.Placer(ici, (hauteur - x.Cadre.sizeDelta.y) / 2).Regler(c.Geste); }
                    ici += l + ENTRE;
                }
                for (int k = 0; k < textes.Count; k++) textes[k].gameObject.SetActive(k < t); for (int k = 0; k < icones.Count; k++) icones[k].gameObject.SetActive(k < i); for (int k = 0; k < jauges.Count; k++) jauges[k].rail.gameObject.SetActive(k < j); for (int k = 0; k < boutons.Count; k++) boutons[k].Montrer(k < b);
            }
            // Une teinte de légende peut être aussi sombre que le panneau : un bord clair la détache.
            static void Cerner(RawImage icone, bool teintee)
            {
                if (!icone.TryGetComponent<Outline>(out var bord)) { if (!teintee) return; bord = icone.gameObject.AddComponent<Outline>(); bord.effectColor = SocleInterface.Couleur("metal"); bord.effectDistance = new Vector2(1, -1); }
                bord.enabled = teintee;
            }
            // Le trait du pied : ce qui est fait, sous toute la rangée, sauf son icône.
            void Avancer(float largeur, float hauteur, Case c)
            {
                if (avance == null) { if (c == null) return; avance = SocleInterface.Cadre(Cadre, "Avance", 0, 0, 0, 2).gameObject.AddComponent<Image>(); avance.raycastTarget = false; }
                if (avance.gameObject.activeSelf != (c != null)) avance.gameObject.SetActive(c != null); if (c == null) return;
                float x = RETRAIT + Pieces.ICONE + ENTRE; avance.rectTransform.anchoredPosition = new Vector2(x, -(hauteur - 2)); avance.rectTransform.sizeDelta = new Vector2(Mathf.Clamp01(c.Part) * (largeur - x - RETRAIT), 2); avance.color = CouleurPleine(c.Ton);
            }
            Text Texte(int k) { while (textes.Count <= k) textes.Add(Pieces.Ecrire(Cadre, "Texte", "", 0, 0, 0, Pieces.LIGNE)); return textes[k]; }
            RawImage Icone(int k) { while (icones.Count <= k) { var x = SocleInterface.Cadre(Cadre, "Icône", 0, 0, Pieces.ICONE, Pieces.ICONE).gameObject.AddComponent<RawImage>(); x.raycastTarget = false; icones.Add(x); chemins.Add(null); } return icones[k]; }
            (Image, Image) Rail(int k) { while (jauges.Count <= k) jauges.Add(PoserUneJauge(Cadre)); return jauges[k]; }
            BoutonIcone Bouton(int k) { while (boutons.Count <= k) boutons.Add(new BoutonIcone(Cadre, 26, 22, 14)); return boutons[k]; }
        }

        internal static (Image rail, Image plein) PoserUneJauge(Transform parent)
        {
            var rail = Pieces.Habiller(SocleInterface.Cadre(parent, "Jauge", 0, 0, 60, 7), Plaque.Rail); var plein = Pieces.Habiller(SocleInterface.Cadre(rail.transform, "Plein", 1, 1, 0, 5), Plaque.Plein); return (rail, plein);
        }
        internal static void Remplir(Image plein, float largeur, float part, Ton ton) { plein.rectTransform.sizeDelta = new Vector2(Mathf.Clamp01(part) * (largeur - 2), 5); plein.color = CouleurPleine(ton); }
        static Color CouleurPleine(Ton ton) => SocleInterface.Couleur(ton == Ton.Mauvais ? "braise" : ton == Ton.Attention ? "ambre" : ton == Ton.Bon ? "mousse" : "or-clair");

        sealed class ChoixDePage
        {
            internal readonly BoutonIcone Bouton; readonly Rang droite;
            internal ChoixDePage(Transform parent) { Bouton = new BoutonIcone(parent, 100, 40, 26) { AGauche = true }; droite = new Rang(Bouton.Cadre); }
            internal void Ecrire(Geste g, float largeur, float hauteur, Case[] change)
            {
                Bouton.Cadre.sizeDelta = new Vector2(largeur, hauteur); var cases = new Case[change.Length + 1]; cases[0] = Case.Libelle(""); Array.Copy(change, 0, cases, 1, change.Length); droite.Ecrire("Ce qui change", largeur - 6, hauteur, null, null, false, false, cases);
                Bouton.Prise = droite.Prise; Bouton.Regler(g);
            }
        }

        sealed class Mesuree
        {
            internal readonly RectTransform Cadre; readonly RawImage icone; readonly Text valeur, variation; readonly Image rail, plein; readonly Infobulle bulle; readonly float largeur; string chemin; const float HAUT_DE_L_ICONE = 38;
            internal Mesuree(Transform parent, float largeur)
            {
                this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Mesure", 0, 0, largeur, 44); var surface = Cadre.gameObject.AddComponent<Image>(); surface.color = Color.clear; bulle = Cadre.gameObject.AddComponent<Infobulle>();
                icone = SocleInterface.Cadre(Cadre, "Icône", 6, 2, HAUT_DE_L_ICONE, HAUT_DE_L_ICONE).gameObject.AddComponent<RawImage>(); icone.raycastTarget = false; valeur = Pieces.Ecrire(Cadre, "Valeur", "", 54, 2, 0, 26, Pieces.GRAND, Ton.Titre); variation = Pieces.Ecrire(Cadre, "Variation", "", 0, 4, 0, 24, Pieces.CORPS);
                (rail, plein) = PoserUneJauge(Cadre); rail.rectTransform.anchoredPosition = new Vector2(54, -31); rail.rectTransform.sizeDelta = new Vector2(largeur - 60, 7);
            }
            internal void Ecrire(string nom, string image, string texte, string change, Ton ton, float? part, Bulle contenu, Texture armes, Ton deLaValeur)
            {
                Cadre.name = nom; if (armes != null) { chemin = null; icone.texture = armes; } else if (chemin != image) { chemin = image; icone.texture = SocleInterface.Planche(image); } icone.rectTransform.sizeDelta = new Vector2(armes != null ? HAUT_DE_L_ICONE / Blasons.PROPORTION : HAUT_DE_L_ICONE, HAUT_DE_L_ICONE); valeur.text = texte; valeur.color = Pieces.Couleur(deLaValeur); float y = part == null ? -8 : -2; valeur.rectTransform.anchoredPosition = new Vector2(54, y); variation.text = change ?? ""; variation.color = Pieces.Couleur(ton);
                variation.rectTransform.anchoredPosition = new Vector2(54 + Mathf.Ceil(valeur.preferredWidth) + 9, y - 2); rail.gameObject.SetActive(part != null); if (part is float p) Remplir(plein, largeur - 60, p, Ton.Normal); bulle.contenu = contenu;
            }
        }

        sealed class CarteDePage
        {
            internal readonly BoutonIcone Bouton; readonly Text nom, etat; readonly Image rail, plein;
            internal CarteDePage(Transform parent)
            {
                Bouton = new BoutonIcone(parent, 90, 74, 32); nom = Pieces.Ecrire(Bouton.Cadre, "Nom", "", 3, 38, 84, 17, 13, Ton.Titre, TextAnchor.MiddleCenter); etat = Pieces.Ecrire(Bouton.Cadre, "État", "", 3, 54, 84, 15, 11, Ton.Sourd, TextAnchor.MiddleCenter); (rail, plein) = PoserUneJauge(Bouton.Cadre);
            }
            internal void Ecrire(Carte c, float largeur, float hauteur)
            {
                Bouton.Cadre.sizeDelta = new Vector2(largeur, hauteur); string titre = c.Geste.Libelle; c.Geste.Libelle = null; Bouton.Regler(c.Geste); c.Geste.Libelle = titre; Bouton.Icone.rectTransform.anchoredPosition = new Vector2(0, 16);
                nom.rectTransform.sizeDelta = etat.rectTransform.sizeDelta = new Vector2(largeur - 6, 16); Pieces.Couper(nom, titre ?? c.Geste.Nom, largeur - 6); nom.color = Pieces.Couleur(c.Geste.Refus == null || c.Geste.Choisi ? Ton.Titre : Ton.Sourd);
                etat.gameObject.SetActive(c.Part == null); Pieces.Couper(etat, c.Etat ?? "", largeur - 6); if (c.Court != null && etat.text != c.Etat) Pieces.Couper(etat, c.Court, largeur - 6); etat.color = Pieces.Couleur(c.Ton); rail.gameObject.SetActive(c.Part != null);
                if (c.Part is float p) { rail.rectTransform.anchoredPosition = new Vector2(8, -59); rail.rectTransform.sizeDelta = new Vector2(largeur - 16, 7); Remplir(plein, largeur - 16, p, Ton.Normal); }
            }
        }

        sealed class Glissiere
        {
            internal readonly RectTransform Cadre; readonly RawImage icone; readonly Slider curseur; readonly Text dit; readonly Infobulle bulle; Func<float, string> dire; Action<float> regler; string chemin; bool muet;
            internal Glissiere(Transform parent, float largeur)
            {
                const float VALEUR = 110; Cadre = SocleInterface.Cadre(parent, "Glissière", 0, 0, largeur, 26); var surface = Cadre.gameObject.AddComponent<Image>(); surface.color = Color.clear; bulle = Cadre.gameObject.AddComponent<Infobulle>();
                icone = SocleInterface.Cadre(Cadre, "Icône", 6, 3, 20, 20).gameObject.AddComponent<RawImage>(); icone.raycastTarget = false; dit = Pieces.Ecrire(Cadre, "Valeur", "", largeur - 6 - VALEUR, 0, VALEUR, 26, Pieces.CORPS, Ton.Normal, TextAnchor.MiddleRight);
                float l = largeur - 6 - VALEUR - 8 - 34; var piste = SocleInterface.Cadre(Cadre, "Curseur", 34, 5, l, 16); var touche = piste.gameObject.AddComponent<Image>(); touche.color = Color.clear;
                Pieces.Habiller(Pieces.Couvrir(piste, "Rail", 0, 5, 0, 4), Plaque.Rail); var aire = Pieces.Couvrir(piste, "Aire", 1, 6, 1, 5); var plein = Pieces.Couvrir(aire, "Plein"); Pieces.Habiller(plein, Plaque.Plein).color = SocleInterface.Couleur("or-clair");
                var course = Pieces.Couvrir(piste, "Course", 5, 0, 5, 0); var poignee = SocleInterface.Cadre(course, "Poignée", 0, 0, 10, 0); var bouton = Pieces.Habiller(poignee, Plaque.Bouton, true); poignee.anchorMin = new Vector2(0, 0); poignee.anchorMax = new Vector2(0, 1); poignee.pivot = new Vector2(.5f, .5f); poignee.sizeDelta = new Vector2(10, 0);
                curseur = piste.gameObject.AddComponent<Slider>(); curseur.fillRect = plein; curseur.handleRect = poignee; curseur.targetGraphic = bouton; curseur.direction = Slider.Direction.LeftToRight; curseur.wholeNumbers = true; curseur.navigation = new Navigation { mode = Navigation.Mode.None };
                curseur.onValueChanged.AddListener(v => { if (muet) return; regler?.Invoke(v); dit.text = dire(v); });
            }
            internal void Ecrire(string nom, string image, float valeur, float maximum, Func<float, string> texte, Action<float> agir, Bulle contenu, bool libre)
            {
                Cadre.name = nom; if (chemin != image) { chemin = image; icone.texture = SocleInterface.Planche(image); } dire = texte; regler = agir; bulle.contenu = contenu; muet = true; curseur.minValue = 0; curseur.maxValue = Mathf.Max(0, maximum); curseur.SetValueWithoutNotify(Mathf.Min(valeur, curseur.maxValue)); muet = false;
                curseur.interactable = libre && maximum > 0; dit.text = texte(curseur.value); dit.color = Pieces.Couleur(curseur.interactable ? Ton.Normal : Ton.Sourd);
            }
        }
    }
}
