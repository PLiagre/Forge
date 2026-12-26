using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Une ligne de légende : une pastille, ce qu'elle nomme, et ce qu'on en dit à droite.
    public sealed class LigneDeLegende
    {
        public const float HAUTEUR = 32, PASTILLE = 22;
        readonly RectTransform cadre; readonly Text mot, compte; readonly Image teinte;

        public LigneDeLegende(Transform parent, float x, float largeur, Color teinte)
        {
            cadre = SocleInterface.Cadre(parent, "Légende", x, 0, largeur, HAUTEUR); this.teinte = Pastille(cadre, 0, (HAUTEUR - PASTILLE) / 2, teinte);
            Text Ecrit(string nom, TextAnchor ou) { var t = SocleInterface.Texte(cadre, "", PASTILLE + 12, 3, largeur - PASTILLE - 12); t.name = nom; t.alignment = ou; t.supportRichText = false; return t; }
            mot = Ecrit("Mot", TextAnchor.UpperLeft); compte = Ecrit("Compte", TextAnchor.UpperRight);
        }

        public bool Visible { set { if (cadre.gameObject.activeSelf != value) cadre.gameObject.SetActive(value); } }
        public void Dire(string compte) => this.compte.text = compte;
        public void Teindre(Color teinte) => this.teinte.color = teinte;
        public void Ecrire(float y, string mot, string compte) { cadre.anchoredPosition = new Vector2(cadre.anchoredPosition.x, -y); this.mot.text = mot; this.compte.text = compte; }

        // Une pastille cernée d'encre : la plus claire des teintes se voit aussi sur le papier.
        internal static Image Pastille(Transform parent, float x, float y, Color teinte)
        {
            SocleInterface.Aplat(SocleInterface.Cadre(parent, "Cerne", x, y, PASTILLE, PASTILLE), SocleInterface.Couleur("encre")); return SocleInterface.Aplat(SocleInterface.Cadre(parent, "Teinte", x + 1, y + 1, PASTILLE - 2, PASTILLE - 2), teinte);
        }
    }

    // Une étiquette de papier qu'un fil tient au-dessus d'un lieu du monde : une pastille et ses mots. Elle laisse passer les clics. Elle se
    // place depuis le milieu de la toile, le lieu à son pied.
    public sealed class EtiquetteDeLieu
    {
        const float BORD = 10; const int NOTE = 16;
        readonly RectTransform cadre, fil;
        public string Mots { get; }
        public Vector2 Taille => cadre.sizeDelta;
        public bool Visible { get => cadre.gameObject.activeSelf; set { if (Visible == value) return; cadre.gameObject.SetActive(value); fil.gameObject.SetActive(value); } }

        public EtiquetteDeLieu(Transform parent, string mots, Color teinte)
        {
            Mots = mots; fil = SocleInterface.Cadre(parent, "Fil", 0, 0, 2, 0); SocleInterface.Aplat(fil, SocleInterface.Couleur("encre")); cadre = SocleInterface.Bandeau(parent, "Étiquette", 0, 0, 0, 0); cadre.GetComponent<Image>().raycastTarget = false;
            var texte = SocleInterface.Texte(cadre, mots, 2 * BORD + LigneDeLegende.PASTILLE, BORD, 600, NOTE); texte.supportRichText = false; texte.horizontalOverflow = HorizontalWrapMode.Overflow; float large = Mathf.Ceil(texte.preferredWidth * 1.12f) + 2, haut = Mathf.Ceil(texte.preferredHeight * 1.1f);
            texte.rectTransform.sizeDelta = new Vector2(large, haut + 2); cadre.sizeDelta = new Vector2(large + LigneDeLegende.PASTILLE + 3 * BORD, haut + 2 * BORD); LigneDeLegende.Pastille(cadre, BORD, BORD + (haut - LigneDeLegende.PASTILLE) / 2, teinte);
            foreach (var r in new[] { cadre, fil }) { r.anchorMin = r.anchorMax = new Vector2(0.5f, 0.5f); r.pivot = new Vector2(0.5f, 0); }
        }

        public void Placer(Vector2 pied, float bas) { cadre.anchoredPosition = new Vector2(Mathf.Round(pied.x), Mathf.Round(bas)); fil.anchoredPosition = pied; fil.sizeDelta = new Vector2(2, Mathf.Round(bas) - pied.y); }
        public void Oter() { Object.Destroy(cadre.gameObject); Object.Destroy(fil.gameObject); }
    }
}
