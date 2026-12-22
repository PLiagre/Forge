using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.Universal;

namespace Forge.Montagne
{
    // La brume, en une passe plein écran après le ciel et avant les transparents (`Brume.shader`). Ses couleurs et sa
    // densité sont des valeurs globales posées par `Ambiance`.
    public sealed class BrumeDeMontagne : ScriptableRendererFeature
    {
        public Shader shader;
        Material materiau; Passe passe;

        sealed class Passe : ScriptableRenderPass
        {
            sealed class Donnees { public Material materiau; }
            public Material materiau;
            public override void RecordRenderGraph(RenderGraph graphe, ContextContainer image)
            {
                var ressources = image.Get<UniversalResourceData>();
                if (materiau == null || ressources.isActiveTargetBackBuffer) return;
                using (var b = graphe.AddRasterRenderPass<Donnees>("Brume de montagne", out var d))
                {
                    d.materiau = materiau;
                    b.SetRenderAttachment(ressources.activeColorTexture, 0, AccessFlags.ReadWrite);
                    b.UseTexture(ressources.cameraDepthTexture);
                    b.SetRenderFunc((Donnees x, RasterGraphContext c) => Blitter.BlitTexture(c.cmd, new Vector4(1, 1, 0, 0), x.materiau, 0));
                }
            }
        }

        public override void Create()
        {
            passe = new Passe { renderPassEvent = RenderPassEvent.BeforeRenderingTransparents };
            passe.ConfigureInput(ScriptableRenderPassInput.Depth);
        }

        public override void AddRenderPasses(ScriptableRenderer renderer, ref RenderingData image)
        {
            if (shader == null || image.cameraData.cameraType == CameraType.Preview || image.cameraData.cameraType == CameraType.Reflection) return;
            if (materiau == null) materiau = CoreUtils.CreateEngineMaterial(shader);
            passe.materiau = materiau;
            renderer.EnqueuePass(passe);
        }

        protected override void Dispose(bool liberer) => CoreUtils.Destroy(materiau);
    }
}
