using System;
using System.Collections.Generic;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Ce qu'une province a bâti et qui se voit de loin (`CelluleDuPaysage.Batis`) : le dessin de sa spécialité, puis celui de sa forteresse, au pied de son bourg, à l'est de la ville. Ils
    // gardent leur taille à l'écran et s'effacent avec les villes en miniature quand la vue descend sur les bourgs. Un dessin qui couvrirait une ville, un nom ou un autre attend que la vue
    // s'approche : il ne cache jamais rien.
    public sealed class SignesDesTerroirs
    {
        public const string RESSOURCE = "Forge/terroirs-de-carte", NOM = "Terroir";
        // Les dessins de la planche, dans l'ordre de ses cases (`3d/local3d/carte/encres.py`), et la hauteur du pied d'un dessin dans la sienne.
        public static readonly IReadOnlyList<string> DESSINS = Array.AsReadOnly(new[] { "vignoble", "alpage", "bergerie", "saline", "mine", "draperie", "forteresse" }); public const float PIED = 26f / 256f;
        // Le côté d'une case sur un écran de `CalquesCarte.ECRAN_DE_REFERENCE_PX` pixels de haut, et de combien son dessin se lève au-dessus du pied de la ville, dont le nom est juste dessous.
        public const float COTE = 42f, LEVE = 2f;
        // Ce qu'une case laisse vide, au moins, à gauche, à droite et en bas, puis en haut ; et ce qui sépare un dessin de ce qui est à sa gauche. En parts de son côté.
        public const float VIDE = .038f, VIDE_EN_HAUT = .22f, ECART = .02f;
        sealed class Signe { internal RectTransform Cadre; internal RawImage Image; }
        struct Terroir { internal long Cellule; internal Vector3 Sol; internal int[] Dessins; }
        readonly List<Signe> signes = new List<Signe>(); readonly List<Terroir> terroirs = new List<Terroir>(); readonly List<(long cellule, string dessin, Rect place)> montres = new List<(long, string, Rect)>(); PaysageLu lu; Texture planche; int poses;
        // Ceux que le monde sert, et ceux qui se montrent à la dernière image avec leur place en pixels de l'écran.
        public int Servis => terroirs.Count;
        public IReadOnlyList<(long cellule, string dessin, Rect place)> Montres => montres;

        // Relit le paysage quand il a changé : une province sans dessin n'a pas de miniature.
        internal void Lire(CarteDessinee carte)
        {
            var paysage = carte.Paysage; if (ReferenceEquals(lu, paysage)) return; lu = paysage; terroirs.Clear(); if (paysage == null) return;
            foreach (var c in paysage.Cellules)
            {
                if (c.Batis.Count == 0) continue; var dessins = new List<int>(); for (int k = 0; k < DESSINS.Count; k++) foreach (string nature in c.Batis) if (nature == DESSINS[k]) dessins.Add(k);
                if (dessins.Count > 0 && carte.PositionSurLaCarte(c.Lieux[0].Place, 0f) is Vector3 sol) terroirs.Add(new Terroir { Cellule = c.CellId, Sol = sol, Dessins = dessins.ToArray() });
            }
        }

        // `prises` : les places déjà tenues à l'écran, des noms et des signes ; les miniatures n'en prennent aucune à un nom, elles passent après lui.
        internal void Poser(Func<Transform> toile, CarteDessinee carte, VillesDeCarte villes, bool montrees, in Regard regard, float k, List<Rect> prises)
        {
            montres.Clear(); poses = 0; Lire(carte); float reste = villes == null ? 1f : 1f - villes.Efface;
            if (montrees && reste > .02f)
                for (int i = 0; i < terroirs.Count; i++)
                {
                    var t = terroirs[i]; Vector3 ici = regard.Place(t.Sol); if (ici.z <= carte.camera.nearClipPlane || !regard.Ecran.Contains(ici) || regard.KmParPixel(t.Sol) * k > VillesDeCarte.KM_PAR_PIXEL_DES_VILLES) continue;
                    // À l'est de la ville quand elle se montre ; sinon à sa place.
                    float cote = Mathf.Round(COTE * k), x = ici.x - cote / 2f; if (villes != null && villes.MiniatureEn(new Vector2(t.Sol.x, t.Sol.z)) is (Vector3 pied, _, float est)) { ici = regard.Place(pied); x = ici.x + est / regard.KmParPixel(pied) + (ECART - VIDE) * cote; }
                    for (int d = 0; d < t.Dessins.Length; d++, x += (1f - 2f * VIDE + ECART) * cote)
                    {
                        var place = new Rect(x, ici.y - PIED * cote + LEVE * k, cote, cote); var plein = Rect.MinMaxRect(place.xMin + VIDE * cote, place.yMin + VIDE * cote, place.xMax - VIDE * cote, place.yMax - VIDE_EN_HAUT * cote);
                        if (Couverte(plein, prises) || villes != null && (Couverte(plein, villes.EmprisesDesVilles) || Couverte(plein, villes.EmprisesDesCapitales)) || Touche(plein)) break; Montrer(toile, t.Dessins[d], place, regard.Ecran.min, reste); montres.Add((t.Cellule, DESSINS[t.Dessins[d]], plein));
                    }
                }
            for (int i = poses; i < signes.Count; i++) if (signes[i].Cadre.gameObject.activeSelf) signes[i].Cadre.gameObject.SetActive(false);
        }
        static bool Couverte(Rect place, IReadOnlyList<Rect> prises) { for (int i = 0; i < prises.Count; i++) if (prises[i].Overlaps(place)) return true; return false; }
        bool Touche(Rect place) { for (int i = 0; i < montres.Count; i++) if (montres[i].place.Overlaps(place)) return true; return false; }

        void Montrer(Func<Transform> toile, int dessin, Rect place, Vector2 coin, float reste)
        {
            if (poses == signes.Count)
            {
                if (planche == null) planche = Resources.Load<Texture2D>(RESSOURCE); var cadre = SocleInterface.Cadre(toile(), NOM, 0, 0, 0, 0); cadre.anchorMin = cadre.anchorMax = Vector2.zero; cadre.pivot = Pieces.CENTRE; cadre.SetAsFirstSibling();
                var image = cadre.gameObject.AddComponent<RawImage>(); image.texture = planche; image.raycastTarget = false; signes.Add(new Signe { Cadre = cadre, Image = image });
            }
            var s = signes[poses++]; if (!s.Cadre.gameObject.activeSelf) s.Cadre.gameObject.SetActive(true); s.Cadre.anchoredPosition = place.center - coin; s.Cadre.sizeDelta = place.size;
            s.Image.uvRect = new Rect(dessin / (float)DESSINS.Count, 0f, 1f / DESSINS.Count, 1f); s.Image.color = new Color(1f, 1f, 1f, reste);
        }
    }
}
