using System.Collections.Generic;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Les images de la province ouverte, prises dans la carte elle-même (`ChambreDeCarte`) : la vue de son bourg, et une vignette par lieu. Il s'en prend une par image de l'écran
    // au plus, la plus attendue d'abord ; une image déjà prise se refait quand des jours ont passé, pour suivre la saison et ce qui se bâtit. Rien ne se prend tant que
    // la page est cachée, et une image attendue laisse voir le fond de son cadre.
    public sealed class PhotosDeProvince : MonoBehaviour
    {
        // La vue se prend de haut et penchée, le bourg un peu sous son milieu, assez large pour montrer son pays ; une vignette ne montre que le lieu et ses champs.
        public const float DEMI_DE_LA_VUE_KM = 9, PENTE_DE_LA_VUE = 55, AU_NORD_DU_BOURG = .62f, DEMI_D_UNE_VIGNETTE_KM = 2.6f, PENTE_D_UNE_VIGNETTE = 48, AU_NORD_DU_LIEU = .08f;
        // Combien de fois le rayon de ce qui y est bâti tient dans la demi-hauteur de ses images : un grand se voit entier.
        public const float RAYONS_DE_LA_VUE = 1.9f, RAYONS_D_UNE_VIGNETTE = .74f;
        public const int JOURS_DE_LA_VUE = 2, JOURS_D_UNE_VIGNETTE = 10; public const float SECONDES_ENTRE_DEUX = 1; const int JOURS_DE_L_ANNEE = 365, FINESSE = 2;

        // Une image, le cadre qui la montre, et ce qu'elle montrait quand elle fut prise.
        sealed class Photo { internal RawImage Cible; internal RenderTexture Image; internal long? Cellule; internal int Rang, Jour; internal bool DuBourg; internal PaysageLu Paysage; internal float Prise; }
        readonly List<Photo> photos = new List<Photo>(); readonly Dictionary<Vector2Int, RenderTexture> plaques = new Dictionary<Vector2Int, RenderTexture>(); CarteDessinee carte; ChambreDeCarte chambre; long? cellule;
        // Le nombre d'images prises depuis l'ouverture.
        public int Prises { get; private set; }
        // Reste-t-il une image attendue dans un cadre montré ?
        public bool EnAttente { get { foreach (var p in photos) if (Montree(p) && p.Cellule != cellule && Motif(p) != null) return true; return false; } }

        public void Installer(CarteDessinee carte) => this.carte = carte;
        // La province à montrer : les images d'une autre s'effacent tout de suite.
        public void Montrer(long? cellule) { if (this.cellule == cellule) return; this.cellule = cellule; foreach (var p in photos) if (p.Cible != null && p.Cellule != cellule) p.Cible.enabled = false; }
        // Le cadre où tient la vue du bourg, et celui de la vignette d'un lieu ; un cadre peut changer de lieu.
        public void Vue(RawImage cible) => Tenir(cible, 0, true); public void Vignette(RawImage cible, int rang) => Tenir(cible, rang, false);
        void Tenir(RawImage cible, int rang, bool duBourg)
        {
            photos.RemoveAll(p => { if (p.Cible != null) return false; Rendre(p.Image); return true; }); var photo = photos.Find(p => p.Cible == cible); if (photo == null) photos.Add(photo = new Photo { Cible = cible, Rang = -1 });
            if (photo.Rang == rang && photo.DuBourg == duBourg) return; photo.Rang = rang; photo.DuBourg = duBourg; photo.Cellule = null; cible.enabled = false;
        }

        void LateUpdate() => Pas(Time.realtimeSinceStartup);
        // Prend une image si une est attendue. Rend vrai si elle l'a été.
        public bool Pas(float maintenant)
        {
            if (cellule == null || carte == null || carte.Sol == null) return false; Photo choisie = null; float presse = 0;
            foreach (var p in photos) if (Montree(p)) { float attente = Presse(p, maintenant); if (attente > presse) { presse = attente; choisie = p; } } return choisie != null && Prendre(choisie, maintenant);
        }
        static bool Montree(Photo p) => p.Cible != null && p.Cible.gameObject.activeInHierarchy;
        // Ce qu'une image attend : une absente passe d'abord, la vue avant les vignettes et les vignettes dans l'ordre ; puis la plus en retard sur le jour de la carte.
        float Presse(Photo p, float maintenant)
        {
            if (p.Cellule != cellule) return Motif(p) == null ? 0 : 1000 + (p.DuBourg ? 1000 : 500 - Mathf.Min(499, p.Rang)); if (maintenant - p.Prise < SECONDES_ENTRE_DEUX) return 0;
            int ecart = Mathf.Abs(carte.Jour - p.Jour); ecart = Mathf.Min(ecart, JOURS_DE_L_ANNEE - ecart); float retard = ecart / (float)(p.DuBourg ? JOURS_DE_LA_VUE : JOURS_D_UNE_VIGNETTE); if (!ReferenceEquals(p.Paysage, carte.Paysage)) retard = Mathf.Max(retard, 1); return retard >= 1 ? retard : 0;
        }
        // Ce qui est bâti en ce lieu sur la carte ; nul tant que la terre n'est pas posée.
        (Vector2 milieu, float rayon)? Motif(Photo p) => cellule is long c ? carte.MotifDuLieu(c, p.Rang) : null;
        // Où regarde la photo d'un lieu, en km locaux, et la demi-hauteur de terre qu'elle montre.
        public static (Vector2 vise, float demi) Cadrer(Vector2 milieu, float rayon, bool duBourg)
        {
            float demi = duBourg ? Mathf.Max(DEMI_DE_LA_VUE_KM, rayon * RAYONS_DE_LA_VUE) : Mathf.Max(DEMI_D_UNE_VIGNETTE_KM, rayon * RAYONS_D_UNE_VIGNETTE); return (milieu + new Vector2(0, demi * (duBourg ? AU_NORD_DU_BOURG : AU_NORD_DU_LIEU)), demi);
        }

        bool Prendre(Photo p, float maintenant)
        {
            if (!(Motif(p) is (Vector2 milieu, float rayon)) || !(p.Cible.canvas is Canvas toile)) return false; Vector2 points = p.Cible.rectTransform.rect.size; if (points.x < 1 || points.y < 1) return false;
            var taille = new Vector2Int(Mathf.CeilToInt(points.x * toile.scaleFactor) * FINESSE, Mathf.CeilToInt(points.y * toile.scaleFactor) * FINESSE); chambre ??= new ChambreDeCarte(carte);
            var (vise, demi) = Cadrer(milieu, rayon, p.DuBourg);
            if (!plaques.TryGetValue(taille, out var plaque) || plaque == null) plaques[taille] = plaque = new RenderTexture(taille.x, taille.y, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "Plaque de la chambre", antiAliasing = 4 };
            if (!chambre.Photographier(plaque, vise, demi, p.DuBourg ? PENTE_DE_LA_VUE : PENTE_D_UNE_VIGNETTE)) return false;
            if (p.Image == null || p.Image.width != taille.x || p.Image.height != taille.y) { Rendre(p.Image); p.Image = new RenderTexture(taille.x, taille.y, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = p.DuBourg ? "Vue de la province" : "Vignette d'un lieu", filterMode = FilterMode.Bilinear }; }
            Graphics.Blit(plaque, p.Image); p.Cible.texture = p.Image; p.Cible.enabled = true; p.Cellule = cellule; p.Jour = carte.Jour; p.Paysage = carte.Paysage; p.Prise = maintenant; Prises++; return true;
        }

        static void Rendre(RenderTexture image) { if (image == null) return; image.Release(); Pieces.Detruire(image); }
        void OnDestroy() { foreach (var p in photos) Rendre(p.Image); photos.Clear(); foreach (var plaque in plaques.Values) Rendre(plaque); plaques.Clear(); chambre?.Dispose(); chambre = null; }
    }
}
