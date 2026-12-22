using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // La ville vue du ciel : la hauteur de la plus haute surface en chaque point, et ce que chaque point du sol voit de ciel.
    // Les shaders y lisent l'abri (pas de neige sous un avant-toit) et l'ombre douce des rues étroites. Refaite quand la
    // ville change, jamais à chaque image.
    public sealed class CarteDuCiel : IDisposable
    {
        const float VIDE = -10000;
        static readonly int CARTE = Shader.PropertyToID("_CarteDuCiel"), OUVERTE = Shader.PropertyToID("_CarteOuverte"), CADRE = Shader.PropertyToID("_CarteDuCielCadre");
        readonly Material hauteur, ouverture;
        RenderTexture carte, ouverte;
        float4[] lue; int cote; Vector4 cadre; int demande; // la carte ouverte, relue pour le processeur : elle arrive quelques images plus tard

        public CarteDuCiel(ReglagesDeMontagne reglages)
        {
            hauteur = new Material(reglages.shaderHauteur); ouverture = new Material(reglages.shaderOuverture);
        }

        // `cadre` : le carré couvert, coin et largeur en mètres. `objets` : ce qui abrite. La hauteur du sol est déjà globale.
        public void Refaire(Vector2 coin, float largeur, int taille, IEnumerable<Renderer> objets)
        {
            if (carte == null || carte.width != taille)
            {
                Liberer();
                carte = new RenderTexture(taille, taille, 24, RenderTextureFormat.RFloat, RenderTextureReadWrite.Linear) { name = "Carte du ciel", filterMode = FilterMode.Bilinear, wrapMode = TextureWrapMode.Clamp };
                ouverte = new RenderTexture(taille / 2, taille / 2, 0, RenderTextureFormat.ARGBFloat, RenderTextureReadWrite.Linear) { name = "Carte ouverte", filterMode = FilterMode.Bilinear, wrapMode = TextureWrapMode.Clamp };
                carte.Create(); ouverte.Create();
            }
            // Vue de dessus : x du monde à droite, z du monde vers le haut de l'image.
            var vue = Matrix4x4.zero;
            vue.m00 = 2 / largeur; vue.m03 = -(2 * coin.x / largeur + 1);
            vue.m12 = 2 / largeur; vue.m13 = -(2 * coin.y / largeur + 1);
            vue.m21 = -1 / 4000f; vue.m23 = 0.5f; // la profondeur descend quand on monte : le plus haut l'emporte
            vue.m33 = 1;
            hauteur.SetMatrix("_VueDuCiel", Orienter(vue));
            using (var cmd = new CommandBuffer { name = "Carte du ciel" })
            {
                cmd.SetRenderTarget(carte);
                cmd.ClearRenderTarget(true, true, new Color(VIDE, 0, 0, 0), 1);
                foreach (var o in objets)
                {
                    if (o == null) continue;
                    for (int i = 0; i < Mathf.Max(1, o.sharedMaterials.Length); i++) cmd.DrawRenderer(o, hauteur, i, 0);
                }
                var cadre = new Vector4(coin.x, coin.y, 1 / largeur, largeur);
                cmd.SetGlobalTexture("_Hauteurs", carte);
                cmd.SetGlobalVector("_Cadre", cadre);
                cmd.SetRenderTarget(ouverte);
                cmd.DrawProcedural(Matrix4x4.identity, ouverture, 0, MeshTopology.Triangles, 3);
                Graphics.ExecuteCommandBuffer(cmd);
            }
            Shader.SetGlobalTexture(CARTE, carte); Shader.SetGlobalTexture(OUVERTE, ouverte);
            Shader.SetGlobalVector(CADRE, new Vector4(coin.x, coin.y, 1 / largeur, 1));
            int rang = ++demande; var k = new Vector4(coin.x, coin.y, 1 / largeur, largeur);
            AsyncGPUReadback.Request(ouverte, 0, TextureFormat.RGBAFloat, r => { if (r.hasError || rang != demande) return; lue = r.GetData<float4>().ToArray(); cote = r.width; cadre = k; });
        }

        // La part du ciel qu'on voit d'un point : la même que `Ouverture` dans les shaders. 1 tant que la carte n'est pas relue.
        public float Ouverture(Vector3 p)
        {
            if (lue == null) return 1;
            float u = (p.x - cadre.x) * cadre.z, v = (p.z - cadre.y) * cadre.z;
            if (u < 0 || v < 0 || u >= 1 || v >= 1) return 1;
            float4 o = lue[(int)(v * cote) * cote + (int)(u * cote)];
            float monte = math.saturate((p.y - o.z) / math.max(o.y, 1.5f));
            return math.lerp(o.x, 1, monte * monte * (3 - 2 * monte));
        }

        // Une image rendue dans une texture est retournée sous Direct3D, et sa profondeur inversée.
        public static Matrix4x4 Orienter(Matrix4x4 m)
        {
            if (SystemInfo.graphicsUVStartsAtTop) { m.m10 = -m.m10; m.m11 = -m.m11; m.m12 = -m.m12; m.m13 = -m.m13; }
            if (SystemInfo.usesReversedZBuffer) { m.m20 = -m.m20; m.m21 = -m.m21; m.m22 = -m.m22; m.m23 = 1 - m.m23; }
            return m;
        }

        void Liberer()
        {
            if (carte != null) { carte.Release(); UnityEngine.Object.Destroy(carte); carte = null; }
            if (ouverte != null) { ouverte.Release(); UnityEngine.Object.Destroy(ouverte); ouverte = null; }
        }

        public void Dispose()
        {
            demande++; lue = null;
            Shader.SetGlobalVector(CADRE, Vector4.zero);
            Liberer();
            UnityEngine.Object.Destroy(hauteur); UnityEngine.Object.Destroy(ouverture);
        }
    }
}
