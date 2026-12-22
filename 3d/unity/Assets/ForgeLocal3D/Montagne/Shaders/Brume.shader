// La brume : plus dense au fond de la vallée, plus claire vers le soleil. Une seule passe sur l'image, après le ciel : elle
// lit la profondeur, et se fond par-dessus. Les montagnes s'y perdent, le bas du ciel aussi.
Shader "Forge/Montagne/Brume"
{
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            Name "Brume"
            ZWrite Off ZTest Always Cull Off
            Blend One SrcAlpha, Zero One
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Pixel
            #pragma target 4.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"
            #include "Brume.hlsl"
            half4 Pixel(Varyings i) : SV_Target
            {
                float z = SampleSceneDepth(i.texcoord);
                bool ciel = z == UNITY_RAW_FAR_CLIP_VALUE;
                float3 p = ComputeWorldSpacePosition(i.texcoord, ciel ? 0.00001 : z, UNITY_MATRIX_I_VP), o = _WorldSpaceCameraPos, v = p - o;
                return Embrumer(o, v, ciel);
            }
            ENDHLSL
        }
    }
}
