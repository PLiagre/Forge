using System.Collections.Generic;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Les noms des lieux, lus de près : chacun sous son bourg, tel que le monde le sert (`/paysage`). Un village que le monde ne nomme pas
    // n'en a pas. Ils paraissent avec les bourgs dessinés et s'effacent avec eux ; de plus loin, la carte dit ses grandes villes et ses pays.
    // Une ville passe avant un bourg, et un grand bourg avant un petit : un nom ne s'écrit jamais sur un autre. Celui du lieu choisi ou désigné passe
    // avant tous, au pied du cercle qui l'entoure.
    public sealed class NomsDesLieux
    {
        // Le corps d'un nom, en pixels sur un écran de 1080 de haut, son écart au bourg, et la part du bourg dessiné où il paraît : celle où le nom des villes en miniature a disparu.
        public const float CORPS_DE_VILLE_PX = 18f, CORPS_DE_BOURG_PX = 14f, MARGE_PX = 5f, PARAIT = 0.5f, LISERE_PX = 1.3f, OMBRE_PX = 1.9f;
        // Au plus tant de noms à la fois : au-delà, ils feraient une liste et plus une carte.
        public const int NOMS_MAX = 70;

        readonly CarteDessinee carte; readonly System.Func<Transform> toile; readonly Dictionary<int, Text> ecrits = new Dictionary<int, Text>(); readonly Stack<Text> libres = new Stack<Text>(); readonly HashSet<int> gardes = new HashSet<int>(); readonly List<int> partis = new List<int>();
        readonly Dictionary<int, (int points, float largeur)> largeurs = new Dictionary<int, (int, float)>(); IReadOnlyList<PlanDeBourg> plans; int[] ordre = new int[0];
        // Les noms montrés à la dernière image, du plus grand au plus petit, et leur place à l'écran.
        public IReadOnlyList<(string nom, Rect place)> Montres => montres;
        readonly List<(string nom, Rect place)> montres = new List<(string, Rect)>();

        public NomsDesLieux(CarteDessinee carte, System.Func<Transform> toile) { this.carte = carte; this.toile = toile; }

        // Un lieu nommé, du plus grand au plus petit ; à égalité, celui que la carte sert d'abord.
        void Ranger()
        {
            var nommes = new List<int>(); for (int l = 0; l < plans.Count; l++) if (plans[l]?.Lieu.Nom != null) nommes.Add(l);
            int Grandeur(int l) => (plans[l].Lieu.Sorte == PaysageLu.VILLE ? 10000 : 0) + 10 * plans[l].Lieu.Maisons + (plans[l].Lieu.Chateau ? 1 : 0);
            nommes.Sort((a, b) => Grandeur(a) != Grandeur(b) ? Grandeur(b).CompareTo(Grandeur(a)) : a.CompareTo(b)); ordre = nommes.ToArray();
        }

        // Écrit les noms des bourgs que la caméra voit, là où aucune des places déjà prises ne les gêne, et prend la place de chacun.
        public void Ecrire(Camera camera, List<Rect> prises)
        {
            montres.Clear(); gardes.Clear(); carte.Sol?.Regler(camera); var bourgs = carte.Sol?.Bourgs; float reste = carte.Sol == null ? 0f : carte.Sol.DePres, force = Mathf.InverseLerp(PARAIT, 1f, reste);
            if (force > 0f)
            {
                if (!ReferenceEquals(plans, bourgs.Plans)) { plans = bourgs.Plans; Ranger(); }
                Rect vue = carte.Sol.Empreinte; float echelle = BourgsDeCarte.Echelle(carte.Sol.Demi) * reste, k = camera.pixelHeight / CalquesCarte.ECRAN_DE_REFERENCE_PX;
                int choisi = Numero(carte.LieuChoisi), designe = Numero(carte.LieuDesigne); if (designe == choisi) designe = -1; var regard = new Regard(camera, carte.transform); float pres = camera.nearClipPlane; Color encre = SocleInterface.Couleur("titre"); encre.a = force;
                for (int n = -2; n < ordre.Length; n++)
                {
                    int l = n == -2 ? choisi : n == -1 ? designe : ordre[n]; bool cerne = l == choisi || l == designe; if (l < 0 || n >= 0 && cerne) continue;
                    PlanDeBourg plan = plans[l]; if (plan?.Lieu.Nom == null || !vue.Contains(new Vector2(plan.X, plan.Z))) continue; if (montres.Count >= NOMS_MAX) break;
                    // Au pied du bourg, sous sa dernière maison, ou sous le cercle qui l'entoure.
                    float sud = cerne ? plan.Rayon + CarteDessinee.MARGE_DU_CERCLE_KM : plan.Sud; Vector3 pied = regard.Place(carte.SurLeSol(plan.X, plan.Z - sud * echelle, 0f)); if (pied.z <= pres) continue;
                    bool ville = plan.Lieu.Sorte == PaysageLu.VILLE; int points = Mathf.Max(CalquesCarte.POINTS_MIN, Mathf.RoundToInt((ville ? CORPS_DE_VILLE_PX : CORPS_DE_BOURG_PX) * k));
                    Text texte = ecrits.TryGetValue(l, out var deja) ? deja : null; float largeur = Largeur(l, ref texte, points), hauteur = 1.25f * points; var place = new Rect(pied.x - largeur / 2f - 4f, pied.y - MARGE_PX * k - hauteur, largeur + 8f, hauteur);
                    if (!regard.Ecran.Overlaps(place) || Prise(place, prises)) continue;
                    if (texte == null) texte = Prendre(l); if (texte.fontSize != points) texte.fontSize = points; if (texte.text != plan.Lieu.Nom) texte.text = plan.Lieu.Nom;
                    if (!texte.enabled) texte.enabled = true; if (texte.color != encre) texte.color = encre;
                    texte.rectTransform.anchoredPosition = new Vector2(Mathf.Round(place.center.x), Mathf.Round(place.center.y)) - regard.Ecran.min; prises.Add(place); montres.Add((plan.Lieu.Nom, place)); gardes.Add(l);
                }
            }
            partis.Clear(); foreach (var paire in ecrits) if (!gardes.Contains(paire.Key)) partis.Add(paire.Key);
            foreach (int l in partis) { Text t = ecrits[l]; ecrits.Remove(l); if (t == null) continue; t.enabled = false; libres.Push(t); }
        }
        int Numero((long cellId, long rang)? lieu) => lieu is (long cellId, long rang) ? carte.LieuPose(cellId, rang) : -1;
        static bool Prise(Rect place, List<Rect> prises) { for (int k = 0; k < prises.Count; k++) if (prises[k].Overlaps(place)) return true; return false; }
        // La largeur d'un nom à ce corps, dite une fois par la police.
        float Largeur(int l, ref Text texte, int points)
        {
            if (largeurs.TryGetValue(l, out var connue) && connue.points == points) return connue.largeur;
            texte = texte != null ? texte : Prendre(l); texte.fontSize = points; texte.text = plans[l].Lieu.Nom; float largeur = texte.preferredWidth; largeurs[l] = (points, largeur); return largeur;
        }
        Text Prendre(int l)
        {
            Text texte = null; while (texte == null && libres.Count > 0) texte = libres.Pop();
            if (texte == null)
            {
                texte = new GameObject("Nom d'un lieu", typeof(RectTransform)).AddComponent<Text>(); texte.transform.SetParent(toile(), false); texte.font = SocleInterface.Police(titre: true); texte.alignment = TextAnchor.MiddleCenter; texte.raycastTarget = false; texte.supportRichText = false;
                texte.horizontalOverflow = HorizontalWrapMode.Overflow; texte.verticalOverflow = VerticalWrapMode.Overflow; var cadre = texte.rectTransform; cadre.anchorMin = cadre.anchorMax = Vector2.zero; cadre.pivot = new Vector2(.5f, .5f); cadre.sizeDelta = Vector2.zero;
                // Un trait d'encre, puis une ombre plus large et légère : un nom se lit sur la neige comme sur un bois.
                foreach (var (ecart, force) in new[] { (LISERE_PX, .95f), (OMBRE_PX, .32f) }) { var lisere = texte.gameObject.AddComponent<Outline>(); Color encre = SocleInterface.Couleur("creux"); encre.a = force; lisere.effectColor = encre; lisere.effectDistance = new Vector2(ecart, -ecart); }
            }
            texte.enabled = false; ecrits[l] = texte; return texte;
        }
    }
}
