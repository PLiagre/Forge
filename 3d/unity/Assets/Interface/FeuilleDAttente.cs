using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Ce qui couvre la carte tant qu'elle n'est pas dessinée : une feuille de parchemin, les rhumbs qui la traversent, une rose des vents qui cherche le nord, et ce qu'on attend.
    // Elle est sous tout le reste de l'écran et n'arrête aucun clic. Quand la carte est dessinée et ses pays coloriés, elle s'efface ; des pays qui ne viennent pas ne la
    // retiennent pas plus de `PATIENCE_S`.
    public sealed class FeuilleDAttente
    {
        public const string NOM = "Feuille d'attente", EN_CHEMIN = "La carte se déroule…";
        public const float LEVER_S = .9f, PATIENCE_S = 5;
        // La rose, en points de la toile : le côté de son image, dont son disque prend les deux tiers, et à quelle distance sous son milieu s'écrit le texte.
        const float COTE_DE_LA_ROSE = 600, SOUS_LA_ROSE = 292, RHUMBS = 16, LONG_DES_RHUMBS = 2600;
        // La carte de la rose bat comme celle d'un compas qu'on vient de toucher : de combien de degrés, en combien de secondes, ce qu'il en reste d'une seconde à l'autre, et quand on la touche encore.
        const float ECART = 13, BATTEMENT_S = 2.4f, CALME = .42f, REPRISE_S = 7.2f;
        // Les ornements de la mer, autour d'elle : lequel (`DessinsDeCarte.CaseDOrnement`), sa place depuis le milieu et son côté.
        static readonly (int lequel, float x, float y, float cote)[] AUTOUR = { (1, 500, 215, 270), (2, 520, -225, 250), (3, -500, -215, 280), (4, -505, 225, 260) };

        readonly RectTransform cadre, rose; readonly CanvasGroup tout; readonly Text texte; double? dessineeDepuis, leveeDepuis;

        public FeuilleDAttente(Transform toile)
        {
            cadre = Pieces.Couvrir(toile, NOM); cadre.SetAsFirstSibling(); tout = cadre.gameObject.AddComponent<CanvasGroup>(); tout.interactable = tout.blocksRaycasts = false;
            Poser("Parchemin", MatieresCabinet.Parchemin, Image.Type.Tiled); Color encre = SocleInterface.Couleur("encre");
            // Les vents pleins à l'encre, les demi-vents au vert, les quarts au rouge, comme sur un portulan.
            for (int k = 0; k < RHUMBS; k++)
            {
                var trait = Milieu(SocleInterface.Cadre(cadre, "Rhumb", 0, 0, LONG_DES_RHUMBS, 3), 0, 0).gameObject.AddComponent<Image>(); trait.sprite = MatieresCabinet.De(Plaque.Rhumb); trait.raycastTarget = false; trait.rectTransform.localEulerAngles = new Vector3(0, 0, 180f * k / RHUMBS);
                Color c = k % 4 == 0 ? encre : SocleInterface.Couleur(k % 2 == 0 ? "vert-de-gris" : "sang"); c.a = k % 4 == 0 ? .5f : .42f; trait.color = c;
            }
            Poser("Brunissure", MatieresCabinet.Brunissure, Image.Type.Simple);
            var ornements = Resources.Load<Texture2D>(DecorDeCarte.ORNEMENTS); foreach (var o in AUTOUR) Orner(ornements, "Ornement " + o.lequel, o.lequel, o.x, o.y, o.cote); rose = Orner(ornements, "Rose des vents", 0, 0, 0, COTE_DE_LA_ROSE);
            texte = Pieces.Ecrire(cadre, CabinetDeCarte.ETAT, EN_CHEMIN, 0, 0, 1100, 84, Pieces.ANNONCE, Ton.Normal, TextAnchor.UpperCenter, true); texte.horizontalOverflow = HorizontalWrapMode.Wrap; texte.color = encre; Milieu(texte.rectTransform, 0, -SOUS_LA_ROSE - 42);
        }
        static RectTransform Milieu(RectTransform r, float x, float y) { r.anchorMin = r.anchorMax = r.pivot = Pieces.CENTRE; r.anchoredPosition = new Vector2(x, y); return r; }
        void Poser(string nom, Sprite matiere, Image.Type maniere) { var image = Pieces.Couvrir(cadre, nom).gameObject.AddComponent<Image>(); image.sprite = matiere; image.type = maniere; image.raycastTarget = false; }
        RectTransform Orner(Texture2D planche, string nom, int lequel, float x, float y, float cote)
        {
            var image = Milieu(SocleInterface.Cadre(cadre, nom, 0, 0, cote, cote), x, y).gameObject.AddComponent<RawImage>(); image.texture = planche; image.enabled = planche != null; image.uvRect = DessinsDeCarte.CaseDOrnement(lequel); image.raycastTarget = false; return image.rectTransform;
        }

        // Couvre-t-elle encore la carte, tout entière ou en s'effaçant ?
        public bool Montree => cadre.gameObject.activeSelf;
        // Ce qu'il en reste, de 1 à 0.
        public float Reste => Montree ? tout.alpha : 0;

        // `absence` : pourquoi la carte ne se dessine pas, nul tant qu'elle s'attend.
        public void Afficher(bool dessinee, bool coloriee, string absence, double maintenant)
        {
            if (!dessinee) { dessineeDepuis = leveeDepuis = null; cadre.gameObject.SetActive(true); tout.alpha = 1; string dit = absence ?? EN_CHEMIN; if (texte.text != dit) texte.text = dit; }
            if (!Montree) return; float t = Mathf.Repeat((float)(maintenant % REPRISE_S), REPRISE_S); rose.localEulerAngles = new Vector3(0, 0, absence != null ? 0 : ECART * Mathf.Pow(CALME, t) * Mathf.Sin(2 * Mathf.PI * t / BATTEMENT_S)); if (!dessinee) return;
            dessineeDepuis = dessineeDepuis ?? maintenant; if (leveeDepuis == null && (coloriee || maintenant - dessineeDepuis >= PATIENCE_S)) leveeDepuis = maintenant; if (leveeDepuis == null) return;
            float reste = 1 - Mathf.Clamp01((float)(maintenant - leveeDepuis.Value) / LEVER_S); tout.alpha = reste * reste * (3 - 2 * reste); if (reste <= 0) cadre.gameObject.SetActive(false);
        }
    }
}
