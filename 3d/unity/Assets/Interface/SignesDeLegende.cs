using System.Collections.Generic;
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

    // Où poser une étiquette : au-dessus de son lieu ; si la place est prise, au plus près de là, tout entière à l'écran.
    public static class PlaceDesEtiquettes
    {
        const float FIL = 14, ECART = 7; // ce que le fil prend au moins d'écran, et ce qui sépare deux étiquettes

        // `pris` : les feuillets et les étiquettes déjà posées. Faute d'une place libre, elle reste au-dessus de son lieu.
        public static Rect Trouver(Vector2 pied, Vector2 taille, Rect ecran, IReadOnlyList<Rect> pris)
        {
            float Borner(float v, float bas, float haut) => Mathf.Max(bas, Mathf.Min(v, haut)); Vector2 coin = ecran.max - taille, ici = new Vector2(Borner(pied.x - taille.x / 2, ecran.xMin, coin.x), Borner(pied.y + FIL, ecran.yMin, coin.y));
            bool Libre(Rect r) { if (r.Contains(pied)) return false; for (int i = 0; i < pris.Count; i++) if (r.Overlaps(pris[i])) return false; return true; }
            var meilleure = new Rect(ici, taille); if (Libre(meilleure)) return meilleure;
            var xs = new List<float> { ici.x, pied.x + FIL, pied.x - FIL - taille.x }; var ys = new List<float> { ici.y, pied.y - FIL - taille.y }; foreach (var p in pris) { xs.Add(p.xMax + ECART); xs.Add(p.xMin - ECART - taille.x); ys.Add(p.yMax + ECART); ys.Add(p.yMin - ECART - taille.y); }
            float moindre = float.MaxValue; foreach (float x in xs) foreach (float y in ys)
            {
                float ecart = Mathf.Abs(x - ici.x) + Mathf.Abs(y - ici.y); if (ecart >= moindre || x < ecran.xMin || y < ecran.yMin || x > coin.x || y > coin.y) continue;
                var r = new Rect(x, y, taille.x, taille.y); if (Libre(r)) { moindre = ecart; meilleure = r; }
            }
            return meilleure;
        }
    }

    // Une étiquette de papier qu'un fil tient à un lieu du monde : une pastille et ses mots. Elle laisse passer les clics. Elle se place
    // depuis le milieu de la toile, et son fil passe sous toutes les étiquettes du même parent.
    public sealed class EtiquetteDeLieu
    {
        const float BORD = 10; const int NOTE = 16;
        readonly RectTransform cadre, fil;
        public string Mots { get; }
        public Vector2 Taille => cadre.sizeDelta;
        public bool Visible { get => cadre.gameObject.activeSelf; set { if (Visible == value) return; cadre.gameObject.SetActive(value); fil.gameObject.SetActive(value); } }

        public EtiquetteDeLieu(Transform parent, string mots, Color teinte)
        {
            Mots = mots; fil = SocleInterface.Cadre(parent, "Fil", 0, 0, 2, 0); fil.SetAsFirstSibling(); SocleInterface.Aplat(fil, SocleInterface.Couleur("encre")); cadre = SocleInterface.Bandeau(parent, "Étiquette", 0, 0, 0, 0); cadre.GetComponent<Image>().raycastTarget = false;
            var texte = SocleInterface.Texte(cadre, mots, 2 * BORD + LigneDeLegende.PASTILLE, BORD, 600, NOTE); texte.supportRichText = false; texte.horizontalOverflow = HorizontalWrapMode.Overflow; float large = Mathf.Ceil(texte.preferredWidth * 1.12f) + 2, haut = Mathf.Ceil(texte.preferredHeight * 1.1f);
            texte.rectTransform.sizeDelta = new Vector2(large, haut + 2); cadre.sizeDelta = new Vector2(large + LigneDeLegende.PASTILLE + 3 * BORD, haut + 2 * BORD); LigneDeLegende.Pastille(cadre, BORD, BORD + (haut - LigneDeLegende.PASTILLE) / 2, teinte);
            foreach (var r in new[] { cadre, fil }) { r.anchorMin = r.anchorMax = new Vector2(0.5f, 0.5f); r.pivot = new Vector2(0.5f, 0); }
        }

        // Pose l'étiquette dans ce rectangle, et tend son fil du lieu au bord le plus proche.
        public void Placer(Vector2 pied, Rect ou)
        {
            cadre.anchoredPosition = new Vector2(Mathf.Round(ou.center.x), Mathf.Round(ou.yMin)); var bout = new Vector2(Mathf.Clamp(pied.x, ou.xMin + BORD, ou.xMax - BORD), Mathf.Clamp(pied.y, ou.yMin, ou.yMax));
            fil.anchoredPosition = pied; fil.sizeDelta = new Vector2(2, Vector2.Distance(pied, bout)); fil.localRotation = Quaternion.FromToRotation(Vector3.up, bout - pied);
        }
        public void Oter() { Object.Destroy(cadre.gameObject); Object.Destroy(fil.gameObject); }
    }
}
