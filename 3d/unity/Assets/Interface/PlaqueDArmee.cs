using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // La plaque d'une armée, à l'écran, au-dessus de sa figurine : une bande à la couleur de son pays, le signe de ce qu'elle fait (en marche, au siège, au camp) et le
    // nombre de ses hommes. Elle garde sa taille à toute distance ; celle de l'armée que le joueur tient, ou a sous la souris, est cerclée d'or.
    public sealed class PlaqueDArmee
    {
        public const string NOM = "Plaque d'armée"; public const float HAUTEUR = 26, BANDE = 6, SIGNE = 18, MARGE = 5; const float BORD = 2;
        public readonly RectTransform Cadre; public readonly Text Nombre; readonly RectTransform bande, signe; readonly Image fond, couleur; readonly RawImage icone; string chemin; bool? cerclee;

        public PlaqueDArmee(Transform toile)
        {
            Cadre = SocleInterface.Cadre(toile, NOM, 0, 0, 0, HAUTEUR); Cadre.anchorMin = Cadre.anchorMax = Vector2.zero; Cadre.pivot = new Vector2(.5f, .5f); fond = Pieces.Habiller(Cadre, Plaque.Infobulle);
            bande = SocleInterface.Cadre(Cadre, "Pays", 0, 0, BANDE, 0); couleur = bande.gameObject.AddComponent<Image>(); couleur.raycastTarget = false; icone = SocleInterface.Icone(Cadre, "AlertesEtOrdres/camp", 0, 0, SIGNE); signe = icone.rectTransform;
            Nombre = SocleInterface.Texte(Cadre, "", 0, 0, 0, Pieces.VALEUR); Nombre.font = SocleInterface.Police(titre: true); Nombre.color = Pieces.Couleur(Ton.Titre); Nombre.alignment = TextAnchor.MiddleLeft; Nombre.horizontalOverflow = HorizontalWrapMode.Overflow; Nombre.verticalOverflow = VerticalWrapMode.Overflow; Nombre.raycastTarget = false;
        }

        public bool Montree { get => Cadre.gameObject.activeSelf; set { if (Cadre.gameObject.activeSelf != value) Cadre.gameObject.SetActive(value); } }

        // Ce que la plaque dit, à la taille `k` de l'écran rapportée à celui de référence ; rend sa largeur en pixels.
        public float Ecrire(string nombre, Color pays, string dessin, bool tenue, float k, int points)
        {
            if (Nombre.text != nombre) Nombre.text = nombre; if (Nombre.fontSize != points) Nombre.fontSize = points; couleur.color = pays; if (chemin != dessin) { chemin = dessin; icone.texture = SocleInterface.Planche(dessin); }
            if (cerclee != tenue) { cerclee = tenue; fond.sprite = MatieresCabinet.De(tenue ? Plaque.Choisi : Plaque.Infobulle); }
            float ecrit = Mathf.Ceil(Nombre.preferredWidth), haut = HAUTEUR * k, large = (BORD + BANDE + MARGE + SIGNE + MARGE + MARGE + BORD) * k + ecrit; Cadre.sizeDelta = new Vector2(large, haut);
            Poser(bande, BORD * k, BORD * k, BANDE * k, haut - 2 * BORD * k); Poser(signe, (BORD + BANDE + MARGE) * k, (haut - SIGNE * k) / 2, SIGNE * k, SIGNE * k); Poser(Nombre.rectTransform, (BORD + BANDE + MARGE + SIGNE + MARGE) * k, 0, ecrit, haut); return large;
        }
        static void Poser(RectTransform cadre, float x, float y, float largeur, float hauteur) { cadre.anchoredPosition = new Vector2(x, -y); cadre.sizeDelta = new Vector2(largeur, hauteur); }
    }
}
