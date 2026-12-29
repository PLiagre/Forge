using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Pont {
    // Les arbres de la carte. Chaque place d'une grille qui couvre la vue en porte un si le sol y est peint en bois : la même fonction en
    // décide (`Terre.hlsl`), sur la carte graphique, et rien n'est rangé ici. Le climat, l'eau et le relief disent son essence : un chêne ou un
    // hêtre en plaine, un épicéa ou un mélèze en montagne, un pin parasol ou un olivier au midi, un palmier au désert. Tous gardent
    // entre eux leurs vraies tailles, bien plus grandes que nature. Quand la vue monte, une place sur quatre reste et les autres
    // s'effacent peu à peu, avant que l'écart de la grille ne double : aucun arbre ne saute ni ne change de place.
    public sealed class ArbresDeCarte : IDisposable {
        public const string SHADER = "Forge/ArbreDeCarte";
        // Les essences, dans l'ordre où le shader les nomme.
        public static readonly string[] ESSENCES = { "chene", "hetre", "tilleul", "frene", "bouleau", "peuplier", "saule", "fruitier", "meleze", "epicea", "sapin", "pin", "parasol", "cypres", "olivier", "yeuse", "palmier", "buisson", "genet", "bruyere", "roseau", "rocher" };
        // L'écart entre deux places au plus près, en km, puis en parts de la demi-hauteur de la vue. Un mètre d'un arbre, en km ; un arbre grandit
        // avec la vue au-delà de cette demi-hauteur ; entre les deux dernières, les arbres s'en vont un à un, chacun à sa taille.
        private const float ECART_KM = 0.36f, ECART = 0.0112f, KM_PAR_METRE = 0.040f, DEMI_VRAIE_KM = 30f, EFFACES_DE_KM = 120f, EFFACES_A_KM = 185f;
        // Un arbre s'écarte au plus de tant de km de sa place : la grille déborde de la vue d'autant.
        private const float DEBORD_KM = 4f; private const int NIVEAUX = 4, ARBRES_MAX = 400000, FORMES_MAX = 64;
        private static readonly int GRILLE = Shader.PropertyToID("_Arbres"), CADRE = Shader.PropertyToID("_ArbresCadre"), PLANTS = Shader.PropertyToID("_Plants"), RESTE = Shader.PropertyToID("_ArbresReste");
        private readonly Material materiau; private readonly GraphicsBuffer indices, aucun; private readonly MaterialPropertyBlock bloc = new MaterialPropertyBlock(), desPlants = new MaterialPropertyBlock(); private readonly int passeDesOmbres;
        public int Places { get; private set; } // au dernier dessin

        private ArbresDeCarte(Material materiau) {
            this.materiau = materiau; indices = new GraphicsBuffer(GraphicsBuffer.Target.Index, 6, sizeof(ushort)); indices.SetData(new ushort[] { 0, 2, 1, 1, 2, 3 }); passeDesOmbres = materiau.FindPass("Porter");
            aucun = new GraphicsBuffer(GraphicsBuffer.Target.Structured, 1, Marshal.SizeOf<PlanDeBourg.Plant>()); aucun.SetData(new PlanDeBourg.Plant[1]); materiau.SetBuffer(PLANTS, aucun);
        }
        // Nul sans son shader ou sans sa planche : la carte se dessine sans arbres.
        public static ArbresDeCarte Planter(DecorDeCarte decor) {
            Shader dessin = Resources.Load<Shader>("Forge/ArbreDeCarte"); if (dessin == null || decor.arbres == null || decor.lumieres == null || decor.silhouettes.Length == 0) return null;
            var materiau = new Material(dessin) { name = "Arbres de la carte" }; materiau.SetTexture("_Planche", decor.arbres); materiau.SetTexture("_Lumieres", decor.lumieres);
            // Une forme : la hauteur du milieu de son image et son côté, en mètres, puis sa première case avec ses feuilles, et sans. Une essence : sa première
            // forme, et combien elle en a.
            var formes = new List<Vector4>(); var essences = new Vector4[ESSENCES.Length];
            for (int e = 0; e < essences.Length; e++) {
                int debut = formes.Count; float nue = -1f; foreach (DecorDeCarte.Silhouette s in decor.silhouettes) if (s.nue && s.essence == ESSENCES[e]) { nue = s.premiere; break; }
                DecorDeCarte.Silhouette avant = default;
                foreach (DecorDeCarte.Silhouette s in decor.silhouettes) {
                    if (s.essence != ESSENCES[e]) continue; if (s.nue) { if (Mathf.Approximately(s.demi, avant.demi)) formes[formes.Count - 1] = new Vector4(avant.milieu, 2f * avant.demi, avant.premiere, s.premiere); continue; }
                    formes.Add(new Vector4(s.milieu, 2f * s.demi, s.premiere, nue < 0f ? s.premiere : nue)); avant = s;
                }
                essences[e] = new Vector4(debut, formes.Count - debut, 0f, 0f); if (formes.Count == debut) return null;
            }
            if (formes.Count > FORMES_MAX || decor.elevations.Length != 4) return null; while (formes.Count < FORMES_MAX) formes.Add(Vector4.zero);
            materiau.SetVectorArray("_Formes", formes); materiau.SetVectorArray("_Essences", essences); materiau.SetVector("_Cases", new Vector4(decor.colonnes, decor.rangees, decor.arbres.width / (float)decor.colonnes, 0f));
            materiau.SetVector("_Elevations", new Vector4(decor.elevations[0], decor.elevations[1], decor.elevations[2], decor.elevations[3]) * Mathf.Deg2Rad); materiau.SetVector("_Pleins", new Vector4(decor.soleil, decor.ciel, 0f, 0f));
            return new ArbresDeCarte(materiau);
        }
        public void Dispose() { indices.Dispose(); aucun.Dispose(); if (Application.isPlaying) UnityEngine.Object.Destroy(materiau); else UnityEngine.Object.DestroyImmediate(materiau); }

        // Ce qu'il reste des arbres, pour une vue de cette demi-hauteur.
        public static float Reste(float demi) => 1f - Mathf.SmoothStep(0f, 1f, (demi - EFFACES_DE_KM) / (EFFACES_A_KM - EFFACES_DE_KM));
        // Pose la grille sur cette vue ; faux si aucun arbre ne s'y montre.
        private bool Cadrer(Rect vue, float demi) {
            Places = 0; float reste = Reste(demi); if (reste <= 0f) return false;
            float rang = Mathf.Max(0f, Mathf.Log(demi * ECART / ECART_KM, 2f)); int niveau = Mathf.Min((int)rang, NIVEAUX); float ecart = ECART_KM * (1 << niveau), passage = Mathf.Clamp01(rang - niveau);
            int i0 = Mathf.FloorToInt((vue.xMin - DEBORD_KM) / ecart), j0 = Mathf.FloorToInt((vue.yMin - DEBORD_KM) / ecart), i1 = Mathf.CeilToInt((vue.xMax + DEBORD_KM) / ecart), j1 = Mathf.CeilToInt((vue.yMax + DEBORD_KM) / ecart), colonnes = i1 - i0 + 1, rangees = j1 - j0 + 1;
            if (colonnes <= 0 || rangees <= 0) return false; if ((long)colonnes * rangees > ARBRES_MAX) rangees = ARBRES_MAX / colonnes;
            bloc.Clear(); bloc.SetVector(GRILLE, new Vector4(ECART_KM, niveau, passage, KM_PAR_METRE * Mathf.Max(1f, demi / DEMI_VRAIE_KM))); bloc.SetVector(CADRE, new Vector4(i0, j0, colonnes, 0f)); bloc.SetFloat(RESTE, reste); Places = colonnes * rangees; return true;
        }
        public void Dessiner(Camera camera, Rect vue, float demi, Transform carte) { if (Cadrer(vue, demi)) Dessiner(camera, carte, bloc, Places); }
        private void Dessiner(Camera camera, Transform carte, MaterialPropertyBlock avec, int nombre) => Graphics.RenderPrimitivesIndexed(new RenderParams(materiau) { worldBounds = new Bounds(carte.position, Vector3.one * 1e5f), matProps = avec, camera = camera, layer = SolDeCarte.COUCHE, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false }, MeshTopology.Triangles, indices, 6, 0, nombre);
        // Les mêmes arbres, vus de la lumière.
        internal void Porter(CommandBuffer ordres, Rect vue, float demi) { if (passeDesOmbres >= 0 && Cadrer(vue, demi)) ordres.DrawProcedural(indices, Matrix4x4.identity, materiau, passeDesOmbres, MeshTopology.Triangles, 6, Places, bloc); }

        // Les arbres plantés par les hommes d'un bourg (`PlanDeBourg.Plants`), qui grandissent avec ses maisons.
        private bool Planter(BourgsDeCarte.Lot lot, float demi) {
            if (lot == null || lot.NombreDePlants == 0 || BourgsDeCarte.Reste(demi) <= 0f) return false;
            desPlants.Clear(); desPlants.SetVector(GRILLE, new Vector4(ECART_KM, 0f, 0f, KM_PAR_METRE * BourgsDeCarte.Echelle(demi))); desPlants.SetVector(CADRE, new Vector4(0f, 0f, 1f, 1f)); desPlants.SetBuffer(PLANTS, lot.Plants); return true;
        }
        internal void DessinerLesPlants(Camera camera, BourgsDeCarte.Lot lot, float demi, Transform carte) { if (Planter(lot, demi)) Dessiner(camera, carte, desPlants, lot.NombreDePlants); }
        internal void PorterLesPlants(CommandBuffer ordres, BourgsDeCarte.Lot lot, float demi) { if (passeDesOmbres >= 0 && Planter(lot, demi)) ordres.DrawProcedural(indices, Matrix4x4.identity, materiau, passeDesOmbres, MeshTopology.Triangles, 6, lot.NombreDePlants, desPlants); }
    }
}
