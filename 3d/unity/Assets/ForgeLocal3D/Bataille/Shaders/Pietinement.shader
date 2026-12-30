// Une marque par homme sur l'image du sol piétiné : ses pas d'un côté, le sang de qui est tombé de l'autre. Elles s'ajoutent, de moins en moins.
Shader "Hidden/Forge/Bataille/Piétinement"
{
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            Blend OneMinusDstColor One
            ZWrite Off ZTest Always Cull Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Sommet
            #pragma fragment Pixel
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Common.hlsl"
            StructuredBuffer<float4> _Marques; // où, le rayon, la force ; négative, c'est du sang
            float4 _CadreDesMarques;
            struct Passage { float4 clip : SV_POSITION; float2 coin : TEXCOORD0; nointerpolation float force : TEXCOORD1; };
            static const float2 COINS[6] = { float2(-1, -1), float2(1, 1), float2(1, -1), float2(-1, -1), float2(-1, 1), float2(1, 1) };
            Passage Sommet(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                Passage o; float4 m = _Marques[rang]; float2 uv = (m.xy + COINS[sommet] * m.z * 1.5 - _CadreDesMarques.xy) * _CadreDesMarques.zw; o.clip = float4(uv * 2 - 1, 0.5, 1);
                #if UNITY_UV_STARTS_AT_TOP
                o.clip.y = -o.clip.y;
                #endif
                o.coin = COINS[sommet]; o.force = m.w; return o;
            }
            float4 Pixel(Passage i) : SV_Target { float f = saturate(1 - dot(i.coin, i.coin)); f *= f * abs(i.force); return i.force > 0 ? float4(f, 0, 0, 0) : float4(0, f, 0, 0); }
            ENDHLSL
        }
    }
}
