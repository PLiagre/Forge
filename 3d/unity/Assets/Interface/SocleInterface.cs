using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem.UI;
using UnityEngine.UI;

namespace Forge.Interface
{
    public sealed class SocleInterface : MonoBehaviour
    {
        void Start() => Creer().transform.SetParent(transform, false);

        public const int Corps = 18, Titre = 28, Espacement = 24, HauteurCommande = 44;
        // Le bandeau du haut, et le haut de chaque panneau posé dessous, sur la toile de 1920 × 1080.
        public const float HAUTEUR_DU_BANDEAU = 80, HAUT_DES_PANNEAUX = 96;
        static readonly Dictionary<string, string> Palette = new Dictionary<string, string>
        {
            { "fond", "#211E1A" }, { "papier", "#E8DDC9" }, { "encre", "#302820" },
            { "secondaire", "#625548" }, { "accent", "#345261" }, { "alerte", "#8B342E" },
            { "or", "#B49A61" }, { "accord", "#405444" }, { "mer", "#384A4D" },
            { "pierre", "#1C1B19" }, { "bois-brule", "#2B211B" }, { "metal", "#3E3B33" }, { "sang", "#7A1E19" },
            { "cuivre", "#A8683C" }, { "or-vieilli", "#B49A61" }, { "vert-de-gris", "#5E8C7A" },
            // Les fonds du cabinet, du plus creux au plus en vue, puis ses traits, puis ses écritures.
            { "creux", "#141210" }, { "panneau", "#25211C" }, { "entete", "#3A3025" }, { "bouton", "#40382D" }, { "choisi", "#63502A" }, { "engagement", "#8B3128" },
            { "trait", "#4A4235" }, { "laiton", "#8D7848" }, { "or-clair", "#D2B062" },
            { "titre", "#F1E6CF" }, { "section", "#D8BE82" }, { "sourd", "#A99C86" }, { "mousse", "#9DBF8B" }, { "braise", "#E58A6C" }, { "ambre", "#DDAE52" },
            // Les saisons de la frise.
            { "hiver", "#6E8794" }, { "printemps", "#7C9468" }, { "ete", "#C2A04C" }, { "automne", "#A8683C" }
        };
        public static IReadOnlyList<string> Jetons { get; } = new List<string>(Palette.Keys);

        public static Color Couleur(string nom)
        {
            if (!Palette.TryGetValue(nom, out var hex)) throw new ArgumentException("Jeton absent : " + nom);
            ColorUtility.TryParseHtmlString(hex, out var couleur);
            return couleur;
        }

        // Un voile d'or, à cette part d'opacité : la ligne survolée ou choisie.
        public static Color Voile(float part) { var or = Couleur("or-clair"); or.a = part; return or; }

        // Pigments d'atlas : la teinte politique reste celle reçue, seule sa présentation change.
        public static Color Pigment(Color couleur)
        {
            Color.RGBToHSV(couleur, out float teinte, out float saturation, out float valeur);
            return Color.Lerp(Color.HSVToRGB(teinte, saturation * .38f, .53f + valeur * .08f),
                Couleur("papier"), .16f);
        }

        // Les pigments des pays de la carte politique : sept familles de teinte, brique, ocre, vert, sarcelle, bleu, violet et
        // lie-de-vin, prises à 30°, 75°, 135°, 190°, 250°, 300° et 345° du cercle des teintes perçues (CIE Lab), toutes d'un même
        // chroma sourd (30), chacune en deux clartés (L 58 et 66) ; le papier les patine comme tout pigment d'atlas. Deux familles
        // restent à 44° de teinte et à 17 d'écart (ΔE, CIE 1976) au moins l'une de l'autre, même éclaircies pour un vassal. Le
        // pigment k est de la famille k / 2, la plus sombre de ses deux clartés d'abord.
        static readonly (float teinte, float saturation, float valeur)[] TeintesDesPays =
        {
            (3.2f, .46f, .71f), (3.5f, .42f, .82f), (32.9f, .57f, .61f), (32.6f, .50f, .72f), (109.1f, .39f, .53f), (108.6f, .34f, .63f),
            (178.2f, .84f, .55f), (178.0f, .69f, .65f), (202.4f, .76f, .73f), (203.2f, .66f, .83f), (248.9f, .36f, .71f), (249.3f, .32f, .82f),
            (323.9f, .41f, .68f), (324.3f, .37f, .78f)
        };
        const int CLARTES_D_UNE_FAMILLE = 2;
        public static IReadOnlyList<Color> PigmentsDesPays { get; } = TeintesDesPays
            .Select(t => Color.Lerp(Color.HSVToRGB(t.teinte / 360f, t.saturation, t.valeur), Couleur("papier"), .16f)).ToList();
        // La famille de teinte d'un pigment des pays : deux pigments d'une même famille n'en diffèrent que par la clarté.
        public static int FamilleDuPigment(int pigment) => pigment / CLARTES_D_UNE_FAMILLE;
        // Les noms des sept familles, dans l'ordre des pigments : l'indice rendu par `FamilleDuPigment` y donne le nom de la teinte.
        public static readonly IReadOnlyList<string> NomsDesFamilles = new[] { "brique", "ocre", "vert", "sarcelle", "bleu", "violet", "lie-de-vin" };
        // Les teintes du relief servi, du marais à la haute montagne, comme sur un atlas physique : chacune tirée d'un jeton vers
        // le papier, mate, avec le nom de sa classe et le mot qui dit sa couleur dans la légende.
        public static IReadOnlyList<(string classe, string nom, string mot, Color teinte)> TeintesDuRelief { get; } = new (string, string, string, Color)[]
        {
            ("marais", "marais", "vert-de-gris", Color.Lerp(Couleur("papier"), Couleur("vert-de-gris"), .7f)),
            ("plaine", "plaine", "vert pâle", Color.Lerp(Couleur("papier"), Couleur("accord"), .4f)),
            ("colline", "colline", "ocre", Color.Lerp(Couleur("papier"), Couleur("or-vieilli"), .6f)),
            ("montagne", "montagne", "cuivre", Color.Lerp(Couleur("papier"), Couleur("cuivre"), .75f)),
            ("haute_montagne", "haute montagne", "brun de roche", Color.Lerp(Couleur("papier"), Couleur("secondaire"), .9f))
        };
        // Les quatre mots d'une vue du plan d'une ville, du meilleur au pire : une seule teinte de brique, de plus en plus sombre. L'ordre se
        // lit à la clarté, sans les couleurs ; la légende porte les mots.
        public static IReadOnlyList<Color> TeintesDuPlan { get; } = new[] { "#F2CDB4", "#E2946A", "#9E5443", "#5E1512" }
            .Select(hex => { ColorUtility.TryParseHtmlString(hex, out var teinte); return teinte; }).ToList();
        // Un pigment éclairci de `part` : sa teinte gardée, sa saturation baissée et sa valeur montée de la même part.
        public static Color Eclaircir(Color pigment, float part)
        {
            Color.RGBToHSV(pigment, out float teinte, out float saturation, out float valeur);
            return Color.HSVToRGB(teinte, saturation * (1f - part), valeur + (1f - valeur) * part);
        }
        // Le liseré que partagent les membres d'un ensemble servi (« Saint-Empire ») : un jeton du socle, et le mot qui le dit
        // dans la légende. Un ensemble que la table ne connaît pas prend le jeton commun.
        static readonly Dictionary<string, (string jeton, string mot)> LiseresDesEnsembles = new Dictionary<string, (string, string)> { { "Saint-Empire", ("or-vieilli", "d'or") } };
        const string JETON_D_UN_ENSEMBLE = "cuivre", MOT_D_UN_ENSEMBLE = "de cuivre";
        // Le jeton avivé : sa teinte gardée, sa saturation et sa valeur montées, pour qu'un liseré se lise sur des pigments sourds,
        // le relief l'assombrissant encore.
        public static Color LisereDeLEnsemble(string ensemble)
        {
            Color.RGBToHSV(Couleur(LiseresDesEnsembles.TryGetValue(ensemble, out var l) ? l.jeton : JETON_D_UN_ENSEMBLE), out float teinte, out float saturation, out float valeur);
            return Color.HSVToRGB(teinte, Mathf.Min(1f, saturation * AVIVAGE_DU_LISERE), Mathf.Max(valeur, VALEUR_DU_LISERE));
        }
        const float AVIVAGE_DU_LISERE = 1.6f, VALEUR_DU_LISERE = 0.9f;
        public static string MotDuLisere(string ensemble) => LiseresDesEnsembles.TryGetValue(ensemble, out var l) ? l.mot : MOT_D_UN_ENSEMBLE;

        // Le contraste WCAG 2.1 des jetons, jugé contre la matière que chaque texte ou trait borde.
        public static Color Attenue => Color.Lerp(Couleur("papier"), Couleur("metal"), .30f); // le texte de l'état inactif : une teinte dérivée, pas un jeton
        public enum Usage { Texte, Trait }
        static readonly CultureInfo Fr = CultureInfo.GetCultureInfo("fr-FR");
        public static readonly IReadOnlyList<(string devant, string derriere, Usage usage)> Paires = new (string, string, Usage)[]
        {
            ("papier", "pierre", Usage.Texte), ("papier", "bois-brule", Usage.Texte), ("papier", "metal", Usage.Texte), ("papier", "sang", Usage.Texte),
            ("sang", "papier", Usage.Texte), ("encre", "papier", Usage.Texte), ("secondaire", "papier", Usage.Texte),
            ("or-vieilli", "pierre", Usage.Texte), ("vert-de-gris", "pierre", Usage.Texte), ("attenue", "metal", Usage.Texte),
            ("cuivre", "bois-brule", Usage.Trait), ("cuivre", "papier", Usage.Trait), ("or-vieilli", "bois-brule", Usage.Trait),
            ("papier", "bois-brule", Usage.Trait), ("vert-de-gris", "pierre", Usage.Trait), ("sang", "papier", Usage.Trait),
            ("papier", "panneau", Usage.Texte), ("titre", "panneau", Usage.Texte), ("section", "panneau", Usage.Texte), ("sourd", "panneau", Usage.Texte),
            ("mousse", "panneau", Usage.Texte), ("braise", "panneau", Usage.Texte), ("ambre", "panneau", Usage.Texte),
            ("papier", "creux", Usage.Texte), ("titre", "creux", Usage.Texte), ("sourd", "creux", Usage.Texte), ("mousse", "creux", Usage.Texte), ("braise", "creux", Usage.Texte), ("ambre", "creux", Usage.Texte),
            ("titre", "entete", Usage.Texte), ("sourd", "entete", Usage.Texte), ("titre", "bouton", Usage.Texte), ("titre", "choisi", Usage.Texte), ("titre", "engagement", Usage.Texte),
            ("laiton", "panneau", Usage.Trait), ("or-clair", "bouton", Usage.Trait), ("or-clair", "choisi", Usage.Trait), ("cuivre", "creux", Usage.Trait), ("or-clair", "creux", Usage.Trait)
        };

        internal static Color Teinte(string nom) => nom == "attenue" ? Attenue : Couleur(nom);
        static double Luminance(Color c)
        {
            double Lin(float v) => v <= .03928f ? v / 12.92 : Math.Pow((v + .055) / 1.055, 2.4);
            return .2126 * Lin(c.r) + .7152 * Lin(c.g) + .0722 * Lin(c.b);
        }
        public static double Contraste(Color devant, Color derriere)
        {
            double a = Luminance(devant), b = Luminance(derriere);
            return (Math.Max(a, b) + .05) / (Math.Min(a, b) + .05);
        }
        static string Rapport(double v) => v.ToString("0.0", Fr) + ":1";

        // null si chaque paire tient son seuil (4,5 en texte, 3 en trait), sinon la première fautive.
        public static string Refuse(IEnumerable<(string, string, Usage)> paires)
        {
            foreach (var (devant, derriere, usage) in paires)
            {
                double seuil = usage == Usage.Texte ? 4.5 : 3, mesure = Contraste(Teinte(devant), Teinte(derriere));
                if (mesure < seuil) return devant + " sur " + derriere + " : " + Rapport(mesure) + " < " + Rapport(seuil) + " (" + (usage == Usage.Texte ? "texte" : "trait") + ")";
            }
            return null;
        }

        static void Exiger(string contenu, string nom)
        {
            if (string.IsNullOrWhiteSpace(contenu)) throw new ArgumentException("information absente : " + nom, nom);
        }
        internal static Image Aplat(RectTransform cadre, Color couleur)
        {
            var image = cadre.gameObject.AddComponent<Image>(); image.color = couleur; image.raycastTarget = false;
            return image;
        }

        // Un texte à la hauteur de ses lignes, avec de la marge : la toile le recompose à son échelle (1280 × 720 : 2/3), et un cadre calé à l'échelle 1 couperait la dernière ligne.
        internal static void Ajuster(Text texte) => texte.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, Mathf.Ceil(texte.preferredHeight * 1.1f) + 2);

        // Le registre : chaque garde passe avant la première création, pour ne laisser aucun enfant à un refus.
        public static Text Rubrique(Transform parent, string titre, float x, float y, float largeur, bool sombre = false)
        {
            Exiger(titre, nameof(titre));
            var texte = Texte(parent, string.Join(" ", titre.ToUpper(Fr).Select(c => c.ToString())), x, y, largeur, Titre);
            texte.name = "Rubrique"; texte.color = Couleur(sombre ? "papier" : "sang");
            Ajuster(texte); float bas = y + texte.rectTransform.rect.height + 6;
            for (int i = 0; i < 2; i++) Aplat(Cadre(parent, "Filet", x, bas + 4 * i, largeur, 1), Couleur("metal"));
            return texte;
        }

        // Le titre d'une partie de page : la fonte et l'encre d'une rubrique, à la taille du corps, sur un seul filet. Rend la hauteur prise.
        public static float Intertitre(Transform parent, string titre, float x, float y, float largeur)
        {
            Exiger(titre, nameof(titre));
            var texte = Texte(parent, titre, x, y, largeur); texte.name = "Intertitre"; texte.font = Police(true); texte.color = Couleur("sang"); Ajuster(texte); float haut = texte.rectTransform.rect.height;
            Aplat(Cadre(parent, "Filet", x, y + haut, largeur, 1), Couleur("metal")); return haut + 1;
        }

        public static RectTransform LigneDeCompte(Transform parent, string libelle, decimal? valeur, string unite, float x, float y, float largeur)
        {
            Exiger(libelle, nameof(libelle)); Exiger(unite, nameof(unite));
            var ligne = Cadre(parent, "Ligne " + libelle, x, y, largeur, Corps);
            var gauche = Texte(ligne, libelle, 0, 0, largeur * .4f); gauche.name = "Libellé";
            var droite = Texte(ligne, "", largeur * .4f, 0, largeur * .6f); droite.name = "Valeur"; droite.alignment = TextAnchor.UpperRight;
            EtatsLecture.Mesure(droite, valeur, unite);
            Ajuster(gauche); Ajuster(droite);
            ligne.sizeDelta = new Vector2(largeur, Mathf.Max(gauche.rectTransform.rect.height, droite.rectTransform.rect.height));
            return ligne;
        }

        public static Text PiedDeFeuillet(Transform parent, string date, float x, float y, float largeur)
        {
            Exiger(date, nameof(date));
            var pied = Texte(parent, date, x, y, largeur, 16); pied.name = "Pied de feuillet"; pied.color = Couleur("secondaire");
            return pied;
        }

        public static Text NoteEnMarge(Transform parent, string texte, float x, float y, float largeur)
        {
            Exiger(texte, nameof(texte));
            if (texte.Any(char.IsDigit)) throw new ArgumentException("une note en marge ne porte aucun nombre : « " + texte + " »", nameof(texte));
            var note = Texte(parent, texte, x, y, largeur, 16); note.name = "Note en marge"; note.color = Couleur("secondaire");
            return note;
        }

        public static RectTransform Separateur(Transform parent, float x, float y, float largeur)
        {
            var separateur = Cadre(parent, "Séparateur", x, y, largeur, 9);
            Aplat(Cadre(separateur, "Filet", 0, 4, largeur, 1), Couleur("metal"));
            var losange = Cadre(separateur, "Losange", 0, 0, 8, 8);
            losange.pivot = new Vector2(.5f, .5f); losange.anchoredPosition = new Vector2(largeur / 2, -4.5f); losange.localRotation = Quaternion.Euler(0, 0, 45);
            Aplat(losange, Couleur("metal"));
            return separateur;
        }

        public static Image Sceau(Transform parent, float x, float y)
        {
            var sceau = Cadre(parent, "Sceau", x, y, 28, 28).gameObject.AddComponent<Image>();
            sceau.sprite = MatieresCabinet.SceauDeCire; sceau.raycastTarget = false;
            return sceau;
        }

        static Font serif, sans;
        public static Font Police(bool titre) => titre ? serif != null ? serif : serif = Resources.Load<Font>("Forge/Polices/NotoSerif-Regular") : sans != null ? sans : sans = Resources.Load<Font>("Forge/Polices/NotoSans-Regular");

        public static RectTransform Cadre(Transform parent, string nom, float x, float y, float largeur, float hauteur)
        {
            var rect = new GameObject(nom, typeof(RectTransform)).GetComponent<RectTransform>();
            rect.SetParent(parent, false);
            rect.anchorMin = rect.anchorMax = rect.pivot = new Vector2(0, 1);
            rect.anchoredPosition = new Vector2(x, -y);
            rect.sizeDelta = new Vector2(largeur, hauteur);
            return rect;
        }

        public static Text Texte(Transform parent, string contenu, float x, float y, float largeur, int taille = Corps)
        {
            var texte = Cadre(parent, contenu, x, y, largeur, taille * 3).gameObject.AddComponent<Text>();
            texte.font = Police(taille >= Titre);
            texte.text = contenu;
            texte.fontSize = taille;
            texte.color = Couleur("encre");
            texte.raycastTarget = false;
            return texte;
        }

        // Une icône gravée des planches (`assets/manifeste.json`), carrée, prise sous `Resources/Forge/Icones/` : « BarreDuPays/grain ».
        public const string ICONES = "Forge/Icones/";
        static readonly Dictionary<string, Texture2D> planches = new Dictionary<string, Texture2D>();
        // L'image d'une icône, gardée après sa première lecture. Une icône absente est une faute, jamais un carré blanc.
        public static Texture2D Planche(string chemin)
        {
            if (planches.TryGetValue(chemin, out var lue) && lue != null) return lue;
            lue = Resources.Load<Texture2D>(ICONES + chemin); if (lue == null) throw new ArgumentException("icône absente des planches : " + chemin);
            return planches[chemin] = lue;
        }
        public static RawImage Icone(Transform parent, string chemin, float x, float y, float cote)
        {
            var texture = Planche(chemin);
            var image = Cadre(parent, "Icône " + chemin.Substring(chemin.LastIndexOf('/') + 1), x, y, cote, cote).gameObject.AddComponent<RawImage>();
            image.texture = texture; image.raycastTarget = false;
            return image;
        }

        // Un feuillet nu, sans titre ni filet : une barre de commandes.
        public static RectTransform Bandeau(Transform parent, string nom, float x, float y, float largeur, float hauteur, bool sombre = false)
        {
            var cadre = Cadre(parent, nom, x, y, largeur, hauteur);
            MatieresCabinet.Habiller(cadre.gameObject.AddComponent<Image>(), sombre);
            var ombre = cadre.gameObject.AddComponent<Shadow>();
            ombre.effectDistance = new Vector2(4, -6);
            ombre.effectColor = new Color(0, 0, 0, .35f);
            return cadre;
        }

        public static RectTransform Panneau(Transform parent, string nom, float x, float y, float largeur, float hauteur, bool sombre = false)
        {
            var cadre = Bandeau(parent, nom, x, y, largeur, hauteur, sombre);
            Cadre(cadre, "Filet", Espacement, 70, largeur - 2 * Espacement, 1).gameObject.AddComponent<Image>().color = Couleur("or");
            var titre = Texte(cadre, nom, Espacement, Espacement, largeur - 2 * Espacement, Titre);
            if (sombre) titre.color = Couleur("papier");
            return cadre;
        }

        public static Button Commande(Transform parent, string nom, float x, float y, Action action, bool active = true, string phrase = null)
        {
            if (phrase != null && string.IsNullOrWhiteSpace(phrase)) throw new ArgumentException("phrase vide refusée : " + nom);
            var cadre = Cadre(parent, nom, x, y, 340, HauteurCommande);
            var image = cadre.gameObject.AddComponent<Image>();
            MatieresCabinet.Habiller(image, bouton: true);
            var bouton = cadre.gameObject.AddComponent<Button>();
            bouton.targetGraphic = image;
            var couleurs = bouton.colors;
            couleurs.normalColor = Couleur("secondaire");
            couleurs.highlightedColor = Couleur("accent");
            couleurs.selectedColor = Couleur("accent");
            couleurs.pressedColor = Couleur("fond");
            couleurs.disabledColor = new Color(.40f, .38f, .34f, .65f);
            couleurs.fadeDuration = 0;
            bouton.colors = couleurs;
            bouton.interactable = active;
            bouton.onClick.AddListener(() => action?.Invoke());
            var repere = cadre.gameObject.AddComponent<Outline>();
            repere.effectColor = Couleur("or");
            repere.effectDistance = new Vector2(3, -3);
            repere.enabled = false;
            var focus = cadre.gameObject.AddComponent<EventTrigger>();
            foreach (var type in new[] { EventTriggerType.Select, EventTriggerType.Deselect })
            {
                var entree = new EventTrigger.Entry { eventID = type };
                entree.callback.AddListener(_ => repere.enabled = type == EventTriggerType.Select);
                focus.triggers.Add(entree);
            }
            var texte = Texte(cadre, nom, 0, 0, 340);
            texte.rectTransform.sizeDelta = cadre.sizeDelta;
            texte.alignment = TextAnchor.MiddleCenter;
            texte.color = Couleur("papier");
            EmblemeCommande.Poser(bouton, nom);
            if (phrase != null) cadre.gameObject.AddComponent<Infobulle>().phrase = phrase; // la commande dit ce qu'elle fait au survol
            return bouton;
        }

        // Une commande à cette largeur, son texte et son filet avec elle.
        public static Button Commande(Transform parent, string nom, float x, float y, float largeur, Action action, string phrase = null)
        {
            var bouton = Commande(parent, nom, x, y, action, phrase: phrase); var cadre = (RectTransform)bouton.transform; cadre.sizeDelta = new Vector2(largeur, HauteurCommande);
            var texte = bouton.GetComponentInChildren<Text>(true); texte.rectTransform.sizeDelta = cadre.sizeDelta; texte.supportRichText = false; return bouton;
        }

        // Une commande qui reste enfoncée : le choix en vigueur, le mode où l'on est. Le trait épais de la sélection le dit sans sa couleur. Celle
        // qu'un clic vient d'enfoncer ou de lever perd le focus : sa teinte se lirait comme un état.
        public static void Enfoncer(Button bouton, bool enfonce)
        {
            var choisi = bouton.transform.Find("Choisi"); if (choisi == null ? !enfonce : choisi.gameObject.activeSelf == enfonce) return;
            if (choisi == null) { var taille = ((RectTransform)bouton.transform).sizeDelta; var cadre = Cadre(bouton.transform, "Choisi", 0, 0, taille.x, taille.y); var d = EtatsDuCabinet.De(EtatDuCabinet.Selection); EtatsDuCabinet.Cadre(cadre, 0, d.Epaisseur, taille.x, taille.y, Couleur(d.Trait)); choisi = cadre; }
            choisi.gameObject.SetActive(enfonce); if (EventSystem.current != null && EventSystem.current.currentSelectedGameObject == bouton.gameObject) EventSystem.current.SetSelectedGameObject(null); var c = bouton.colors; c.normalColor = c.highlightedColor = c.selectedColor = Couleur("fond"); if (!enfonce) { c.normalColor = Couleur("secondaire"); c.highlightedColor = c.selectedColor = Couleur("accent"); } bouton.colors = c;
        }

        // La croix d'un panneau : une commande carrée dans son coin haut droit, au même endroit et au même dessin partout ; elle n'écrit aucun texte, sa phrase le dit au survol.
        public static Button Croix(RectTransform panneau, Action fermer, string phrase)
        {
            var croix = Commande(panneau, "Fermer", panneau.sizeDelta.x - Espacement - HauteurCommande, 20, fermer, phrase: phrase);
            EmblemeCommande.Reduire(croix, "croix", new Vector2(HauteurCommande, HauteurCommande));
            return croix;
        }

        public static GameObject Creer()
        {
            var racine = new GameObject("Galerie du socle");
            var evenements = new GameObject("Navigation", typeof(EventSystem), typeof(InputSystemUIInputModule));
            evenements.transform.SetParent(racine.transform);
            var toile = new GameObject("Documents", typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
            toile.transform.SetParent(racine.transform);
            var canvas = toile.GetComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            var echelle = toile.GetComponent<CanvasScaler>();
            echelle.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            echelle.referenceResolution = new Vector2(1920, 1080);
            var fond = Cadre(toile.transform, "Fond", 0, 0, 1920, 1080);
            fond.gameObject.AddComponent<Image>().color = Couleur("fond");
            Texte(fond, "F O R G E", 96, 70, 900, 54).color = Couleur("papier");
            Texte(fond, "LE CABINET  /  GALERIE DU SOCLE", 100, 152, 900).color = Couleur("or");
            var domaine = Panneau(fond, "Le domaine", 96, 242, 980, 610);
            Texte(domaine, "Un territoire, des lieux, des habitants.", 24, 88, 900);
            Texte(domaine, "Les dossiers restent ouverts côte à côte pour éclairer vos choix.", 24, 132, 900);
            var retour = Texte(domaine, "Choisissez une commande pour éprouver le composant.", 24, 470, 900);
            Commande(domaine, "Consulter le dossier", 24, 240, () => retour.text = "Le dossier reste ouvert. Aucun ordre envoyé au monde.",
                phrase: "Ouvre le dossier sans rien envoyer au monde.");
            Commande(domaine, "En attente du monde", 24, 320, null, false, "Indisponible : aucune partie chargée.");
            Texte(domaine, "Commande indisponible : aucune partie chargée.", 24, 380, 900);
            var conseil = Panneau(fond, "Le conseil", 1124, 242, 700, 610);
            Texte(conseil, "Décider peu, mais décider de ce qui compte.", 24, 88, 650);
            Texte(conseil, "Papier clair, encre sombre.\nUn accent de cire pour le focus.", 24, 150, 650);
            var focus = Commande(conseil, "Parcourir au clavier", 24, 240, () => retour.text = "Le conseil et le domaine restent visibles ensemble.",
                phrase: "Passe d'une commande à l'autre avec les flèches ; Entrée agit.");
            Texte(conseil, "Flèches pour parcourir · Entrée pour agir", 24, 320, 650);
            evenements.GetComponent<EventSystem>().firstSelectedGameObject = focus.gameObject;
            evenements.GetComponent<EventSystem>().SetSelectedGameObject(focus.gameObject);
            Texte(fond, "Démonstration visuelle — aucune partie chargée", 96, 924, 1200).color = Couleur("papier");
            Texte(fond, "UI-01  ·  Noto Serif & Noto Sans  ·  Aucun chiffre de simulation", 96, 966, 1500).color = Couleur("or");
            return racine;
        }

#if UNITY_EDITOR
        [UnityEditor.MenuItem("Forge/Interface/Galerie du socle")]
        public static void OuvrirGalerie()
        {
            if (!UnityEditor.SceneManagement.EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            UnityEditor.SceneManagement.EditorSceneManager.NewScene(UnityEditor.SceneManagement.NewSceneSetup.EmptyScene);
            var galerie = new GameObject("Scène du socle", typeof(SocleInterface));
            var camera = new GameObject("Caméra de galerie").AddComponent<Camera>();
            camera.transform.SetParent(galerie.transform);
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = Couleur("fond");
            UnityEditor.EditorApplication.ExecuteMenuItem("Window/General/Game");
            UnityEditor.EditorApplication.isPlaying = true;
        }
#endif
    }
}
