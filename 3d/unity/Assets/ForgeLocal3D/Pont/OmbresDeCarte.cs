using System;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;

namespace Forge.Pont {
    // Les ombres que les maisons et les arbres de la carte portent autour d'eux. Avant chaque image, ce qui se dresse sur le sol se dessine
    // vu de la lumière, dans une image à part que `Terre.hlsl` relit. Cette image se range sur le sol et non devant un œil : ses
    // texels y tombent toujours aux mêmes places quand la vue glisse, et le bord d'une ombre ne tremble pas. Elle couvre ce que
    // la caméra voit, rien de plus, et s'éteint là où une maison ne fait plus que quelques pixels.
    internal sealed class OmbresDeCarte : IDisposable {
        // D'où vient la lumière : de l'ouest, un peu du sud, à trente-sept degrés : la carte se regarde depuis le sud, et les façades qu'elle montre sont au
        // soleil. `Terre.hlsl` la reçoit d'ici ; la planche des arbres est peinte sous la même (`silhouettes.py`).
        public static readonly Vector3 LUMIERE = new Vector3(-0.760f, 0.604f, -0.240f);
        private const int COTE = 4096, SONDES = 9; private const float DEMI_PLEINE_KM = 52f, DEMI_SANS_KM = 85f, PLUS_HAUT_KM = 14f, MARGE_KM = 0.6f, CRAN = 1.12f;
        private static readonly int LUMIERE_ID = Shader.PropertyToID("_TerreLumiere"), PORTEE = Shader.PropertyToID("_TerrePortee"), OMBREE = Shader.PropertyToID("_TerreOmbree"), IMAGE = Shader.PropertyToID("_TerreOmbrage");
        private readonly RenderTexture image; private readonly CommandBuffer ordres = new CommandBuffer { name = "Ombres de la carte" };

        public OmbresDeCarte() {
            image = new RenderTexture(new RenderTextureDescriptor(COTE, COTE, GraphicsFormat.None, GraphicsFormat.D16_UNorm) { shadowSamplingMode = ShadowSamplingMode.CompareDepths }) { name = "Ombres de la carte", filterMode = FilterMode.Bilinear, wrapMode = TextureWrapMode.Clamp, hideFlags = HideFlags.HideAndDontSave }; image.Create();
        }
        public void Dispose() { ordres.Dispose(); image.Release(); if (Application.isPlaying) UnityEngine.Object.Destroy(image); else UnityEngine.Object.DestroyImmediate(image); }
        // Ce qu'il reste de ces ombres pour une vue de cette demi-hauteur.
        public static float Force(float demi) => 1f - Mathf.SmoothStep(0f, 1f, (demi - DEMI_PLEINE_KM) / (DEMI_SANS_KM - DEMI_PLEINE_KM));

        // Range l'image sous ce que cette caméra voit du sol, et rend de quoi y dessiner ; nul si la vue est trop haute pour qu'une ombre s'y lise. `hauteur` : celle du sol dessiné, en km.
        public CommandBuffer Cadrer(Camera camera, Matrix4x4 versLaCarte, float demi, Func<float, float, float> hauteur) {
            Shader.SetGlobalVector(LUMIERE_ID, LUMIERE); float force = Force(demi); if (force <= 0f) { Shader.SetGlobalVector(OMBREE, Vector4.zero); return null; }
            Vector2 bas = Vector2.positiveInfinity, haut = Vector2.negativeInfinity;
            for (int j = 0; j < SONDES; j++) for (int i = 0; i < SONDES; i++) {
                Ray rayon = camera.ViewportPointToRay(new Vector2(i / (SONDES - 1f), j / (SONDES - 1f))); Vector3 o = versLaCarte.MultiplyPoint3x4(rayon.origin), d = versLaCarte.MultiplyVector(rayon.direction).normalized; if (d.y > -1e-3f) continue;
                // Où le regard touche le sol : deux pas suffisent sur une terre aux pentes douces.
                float h = 0f; Vector3 p = Vector3.zero; for (int pas = 0; pas < 3; pas++) { p = o + d * ((h - o.y) / d.y); h = hauteur(p.x, p.z); }
                var q = new Vector2(p.x - h * LUMIERE.x / LUMIERE.y, p.z - h * LUMIERE.z / LUMIERE.y); bas = Vector2.Min(bas, q); haut = Vector2.Max(haut, q);
            }
            if (bas.x > haut.x) { Shader.SetGlobalVector(OMBREE, Vector4.zero); return null; }
            // Le côté va par crans, et le coin par texels : rien ne tremble quand la vue glisse.
            float marge = MARGE_KM + 0.06f * demi, voulu = Mathf.Max(haut.x - bas.x, haut.y - bas.y) + 2f * marge, cote = Mathf.Pow(CRAN, Mathf.Ceil(Mathf.Log(voulu, CRAN))), texel = cote / COTE; Vector2 coin = (bas + haut) / 2f - Vector2.one * cote / 2f; coin = new Vector2(Mathf.Floor(coin.x / texel) * texel, Mathf.Floor(coin.y / texel) * texel);
            Shader.SetGlobalVector(PORTEE, new Vector4(coin.x, coin.y, 1f / cote, 1f / PLUS_HAUT_KM)); Shader.SetGlobalVector(OMBREE, new Vector4(texel, force, COTE, 1f / COTE)); Shader.SetGlobalTexture(IMAGE, image);
            ordres.Clear(); ordres.SetRenderTarget(image, RenderBufferLoadAction.DontCare, RenderBufferStoreAction.Store); ordres.ClearRenderTarget(true, false, Color.clear); return ordres;
        }
        public void Prendre(ScriptableRenderContext contexte) { contexte.ExecuteCommandBuffer(ordres); ordres.Clear(); }
    }
}
