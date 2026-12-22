// Le ciel de la ville de montagne : deux photographies panoramiques qui se fondent d'une saison à l'autre. L'image porte
// c / (1 + c) : le ciel garde sa dynamique dans huit bits. Sous l'horizon, la couleur de l'horizon : le sol ou la brume le cachent.
Shader "Forge/Montagne/Ciel"
{
    Properties
    {
        [NoScaleOffset] _CielA("Ciel de la saison", 2D) = "grey" {}
        [NoScaleOffset] _CielB("Ciel de la saison qui vient", 2D) = "grey" {}
        _Fondu("De l'un à l'autre", Range(0, 1)) = 0
        _TourA("Rotation du premier", Float) = 0
        _TourB("Rotation du second", Float) = 0
        _Clarte("Clarté", Float) = 1
    }
    SubShader
    {
        Tags { "Queue" = "Background" "RenderType" = "Background" "PreviewType" = "Skybox" "RenderPipeline" = "UniversalPipeline" }
        Cull Off ZWrite Off
        Pass
        {
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Pixel
            #pragma target 4.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURE2D(_CielA); TEXTURE2D(_CielB); SAMPLER(sampler_CielA);
            CBUFFER_START(UnityPerMaterial)
            float _Fondu, _TourA, _TourB, _Clarte;
            CBUFFER_END
            #define BAS -6.0 // l'élévation du bas de l'image, en degrés
            struct V { float4 clip : SV_POSITION; float3 dir : TEXCOORD0; };
            V Sommet(float3 p : POSITION) { V o; o.clip = TransformObjectToHClip(p); o.dir = p; return o; }
            half3 Lire(TEXTURE2D(t), float3 d, float tour)
            {
                float2 uv = float2(frac(atan2(d.x, d.z) / TWO_PI + 0.5 + tour / 360), saturate((degrees(asin(clamp(d.y, -1, 1))) - BAS) / (90 - BAS)));
                half3 c = SAMPLE_TEXTURE2D_LOD(t, sampler_CielA, uv, 0).rgb;
                return c / max(1 - c, 0.004);
            }
            half4 Pixel(V i) : SV_Target
            {
                float3 d = normalize(i.dir);
                half3 c = Lire(_CielA, d, _TourA);
                if (_Fondu > 0.001) c = lerp(c, Lire(_CielB, d, _TourB), _Fondu);
                // Un grain d'un demi-niveau casse les paliers d'un ciel lisse.
                float grain = frac(52.9829189 * frac(dot(i.clip.xy, float2(0.06711056, 0.00583715)))) - 0.5;
                return half4(c * _Clarte * (1 + grain / 90), 1);
            }
            ENDHLSL
        }
    }
}
