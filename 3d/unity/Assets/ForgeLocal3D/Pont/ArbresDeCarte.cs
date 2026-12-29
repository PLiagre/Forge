using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Pont {
    // Les arbres de la carte. Chaque place d'une grille qui couvre la vue en porte un si le sol y est peint en bois : la même fonction en
    // décide (`Terre.hlsl`), sur la carte graphique, et rien n'est rangé ici. Un arbre est le cliché d'un arbre de Chambéry, bien plus grand que
    // nature, au moins de tant de pixels à toute hauteur. Quand la vue monte, une place sur quatre reste et les autres s'effacent
    // peu à peu, avant que l'écart de la grille ne double : aucun arbre ne saute ni ne change de place.
    public sealed class ArbresDeCarte : IDisposable {
        public const string SHADER = "Forge/ArbreDeCarte";
        // L'écart entre deux places au plus près, en km ; en parts de la demi-hauteur de la vue, l'écart voulu et la taille d'un arbre, et la plus
        // petite de cette taille en km ; et les demi-hauteurs de vue entre lesquelles les arbres s'effacent.
        private const float ECART_KM = 0.4f, ECART = 0.0125f, TAILLE = 0.0205f, TAILLE_MIN_KM = 0.62f, EFFACES_DE_KM = 120f, EFFACES_A_KM = 185f;
        // Un arbre s'écarte au plus de tant de km de sa place : la grille déborde de la vue d'autant.
        private const float DEBORD_KM = 4f; private const int NIVEAUX = 4, ARBRES_MAX = 400000;
        private static readonly int GRILLE = Shader.PropertyToID("_Arbres"), CADRE = Shader.PropertyToID("_ArbresCadre");
        private readonly Material materiau; private readonly GraphicsBuffer indices; private readonly MaterialPropertyBlock bloc = new MaterialPropertyBlock();
        public int Places { get; private set; } // au dernier dessin

        private ArbresDeCarte(Material materiau) {
            this.materiau = materiau; indices = new GraphicsBuffer(GraphicsBuffer.Target.Index, 6, sizeof(ushort)); indices.SetData(new ushort[] { 0, 2, 1, 1, 2, 3 });
        }
        // Nul sans son shader ou sans ses clichés : la carte se dessine sans arbres.
        public static ArbresDeCarte Planter(DecorDeCarte decor) {
            Shader dessin = Resources.Load<Shader>("Forge/ArbreDeCarte"); if (dessin == null || decor.arbres == null || decor.silhouettes.Length == 0) return null;
            var materiau = new Material(dessin) { name = "Arbres de la carte" }; materiau.SetTexture("_Cliches", decor.arbres); materiau.SetTexture("_Normales", decor.normales);
            // Trois sortes de bois : pour chacune, où commencent ses silhouettes et combien elle en a. Une silhouette : le milieu et le demi-côté de son
            // cliché en parts de sa hauteur, puis sa rangée avec ses feuilles, et sans.
            var formes = new List<Vector4>(); var sortes = new Vector4[3]; string[][] essences = { new[] { "sapin" }, new[] { "meleze" }, new[] { "hetre", "frene", "fruitier" } };
            for (int s = 0; s < sortes.Length; s++) {
                int debut = formes.Count;
                foreach (DecorDeCarte.Silhouette a in decor.silhouettes) {
                    if (a.nue || Array.IndexOf(essences[s], a.essence.Substring(0, a.essence.LastIndexOf('_'))) < 0) continue;
                    int nue = a.rangee; foreach (DecorDeCarte.Silhouette b in decor.silhouettes) if (b.nue && b.essence == a.essence) nue = b.rangee;
                    formes.Add(new Vector4(a.milieu / (2f * a.demi), 0.5f, a.rangee, nue));
                }
                sortes[s] = new Vector4(debut, formes.Count - debut, 0f, 0f); if (formes.Count == debut) return null;
            }
            materiau.SetVectorArray("_Formes", formes); materiau.SetVectorArray("_Sortes", sortes); materiau.SetVector("_Planche", new Vector4(decor.elevations.Length, decor.silhouettes.Length, decor.arbres.width / (float)decor.elevations.Length, 0f));
            materiau.SetVector("_Elevations", new Vector4(decor.elevations[0], decor.elevations.Length > 1 ? decor.elevations[1] : 90f, decor.elevations.Length > 2 ? decor.elevations[2] : 90f, 0f) * Mathf.Deg2Rad);
            return new ArbresDeCarte(materiau);
        }
        public void Dispose() { indices.Dispose(); if (Application.isPlaying) UnityEngine.Object.Destroy(materiau); else UnityEngine.Object.DestroyImmediate(materiau); }

        public void Dessiner(Camera camera, Rect vue, float demi, Transform carte) {
            Places = 0; float reste = 1f - Mathf.SmoothStep(0f, 1f, (demi - EFFACES_DE_KM) / (EFFACES_A_KM - EFFACES_DE_KM)); if (reste <= 0f) return;
            float rang = Mathf.Max(0f, Mathf.Log(demi * ECART / ECART_KM, 2f)); int niveau = Mathf.Min((int)rang, NIVEAUX); float ecart = ECART_KM * (1 << niveau), passage = Mathf.Clamp01(rang - niveau);
            int i0 = Mathf.FloorToInt((vue.xMin - DEBORD_KM) / ecart), j0 = Mathf.FloorToInt((vue.yMin - DEBORD_KM) / ecart), i1 = Mathf.CeilToInt((vue.xMax + DEBORD_KM) / ecart), j1 = Mathf.CeilToInt((vue.yMax + DEBORD_KM) / ecart), colonnes = i1 - i0 + 1, rangees = j1 - j0 + 1;
            if (colonnes <= 0 || rangees <= 0) return; if ((long)colonnes * rangees > ARBRES_MAX) rangees = ARBRES_MAX / colonnes;
            bloc.Clear(); bloc.SetVector(GRILLE, new Vector4(ECART_KM, niveau, passage, Mathf.Max(TAILLE_MIN_KM, TAILLE * demi) * reste)); bloc.SetVector(CADRE, new Vector4(i0, j0, colonnes, 0f)); Places = colonnes * rangees;
            Graphics.RenderPrimitivesIndexed(new RenderParams(materiau) { worldBounds = new Bounds(carte.position, Vector3.one * 1e5f), matProps = bloc, camera = camera, layer = SolDeCarte.COUCHE, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false }, MeshTopology.Triangles, indices, 6, 0, Places);
        }
    }
}
