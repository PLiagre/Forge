using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Où poser une étiquette : au-dessus de son lieu ; si la place est prise, au plus près de là, tout entière à l'écran.
    public static class PlaceDesEtiquettes
    {
        const float FIL = 14, ECART = 7; // ce que le fil prend au moins d'écran, et ce qui sépare deux étiquettes

        // `pris` : les panneaux et les étiquettes déjà posées. Faute d'une place libre, elle reste au-dessus de son lieu.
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

    // La plaque qu'un fil tient à un lieu du monde : son icône et son nom, ce qu'on en dit dessous, et à son bord la teinte de ce qu'on en juge. Elle laisse passer les clics. Elle se place depuis
    // le milieu de la toile, et son fil passe sous toutes les étiquettes du même parent. Une lettre se cale au pixel de l'écran : la plaque se remesure quand l'échelle de la toile change.
    public sealed class EtiquetteDeLieu
    {
        const float BANDE = 5, MARGE = 7, ICONE = 20, HAUT = 5, NOM = 18, DIT = 16, X_DES_MOTS = BANDE + MARGE + ICONE + MARGE;
        readonly RectTransform cadre, fil; readonly Text ecrit, dessous; float echelle;
        public string Mots { get; }
        public Vector2 Taille { get { if (ecrit.pixelsPerUnit != echelle) Mesurer(); return cadre.sizeDelta; } }
        public bool Visible { get => cadre.gameObject.activeSelf; set { if (Visible == value) return; cadre.gameObject.SetActive(value); fil.gameObject.SetActive(value); } }

        public EtiquetteDeLieu(Transform parent, string icone, string nom, string dit, Color teinte)
        {
            Mots = nom + "\n" + dit; fil = SocleInterface.Cadre(parent, "Fil", 0, 0, 2, 0); fil.SetAsFirstSibling(); var trait = fil.gameObject.AddComponent<Image>(); trait.color = SocleInterface.Couleur("or"); trait.raycastTarget = false;
            cadre = SocleInterface.Cadre(parent, "Étiquette", 0, 0, 0, 0); Pieces.Habiller(cadre, Plaque.Infobulle);
            ecrit = Pieces.Ecrire(cadre, "Nom", nom, X_DES_MOTS, HAUT, 0, NOM, Pieces.CORPS, Ton.Titre); dessous = Pieces.Ecrire(cadre, "Ce qu'on en dit", dit, X_DES_MOTS, HAUT + NOM, 0, DIT, Pieces.PETIT, Ton.Normal); Mesurer();
            SocleInterface.Icone(cadre, icone, BANDE + MARGE, (cadre.sizeDelta.y - ICONE) / 2, ICONE); var bande = SocleInterface.Cadre(cadre, "Teinte", 2, 2, BANDE - 1, cadre.sizeDelta.y - 4).gameObject.AddComponent<Image>(); bande.color = teinte; bande.raycastTarget = false;
            foreach (var r in new[] { cadre, fil }) { r.anchorMin = r.anchorMax = new Vector2(.5f, .5f); r.pivot = new Vector2(.5f, 0); }
        }

        void Mesurer()
        {
            echelle = ecrit.pixelsPerUnit; float large = Mathf.Ceil(Mathf.Max(ecrit.preferredWidth, dessous.preferredWidth)) + 1; ecrit.rectTransform.sizeDelta = new Vector2(large, NOM); dessous.rectTransform.sizeDelta = new Vector2(large, DIT); cadre.sizeDelta = new Vector2(X_DES_MOTS + large + MARGE, 2 * HAUT + NOM + DIT);
        }

        // Pose l'étiquette dans ce rectangle, et tend son fil du lieu au bord le plus proche.
        public void Placer(Vector2 pied, Rect ou)
        {
            cadre.anchoredPosition = new Vector2(Mathf.Round(ou.center.x), Mathf.Round(ou.yMin)); var bout = new Vector2(Mathf.Clamp(pied.x, ou.xMin + MARGE, ou.xMax - MARGE), Mathf.Clamp(pied.y, ou.yMin, ou.yMax));
            fil.anchoredPosition = pied; fil.sizeDelta = new Vector2(2, Vector2.Distance(pied, bout)); fil.localRotation = Quaternion.FromToRotation(Vector3.up, bout - pied);
        }
        public void Oter() { Pieces.Detruire(cadre.gameObject); Pieces.Detruire(fil.gameObject); }
    }
}
