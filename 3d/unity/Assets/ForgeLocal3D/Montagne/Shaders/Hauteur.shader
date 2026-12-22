// La hauteur de ce qu'on dessine, en mètres du monde : la carte vue du ciel s'en sert pour savoir ce qui abrite quoi.
Shader "Hidden/Forge/Montagne/Hauteur"
{
    SubShader
    {
        Pass
        {
            ZWrite On ZTest LEqual Cull Off
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Pixel
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            float4x4 _VueDuCiel;
            struct V { float4 clip : SV_POSITION; float y : TEXCOORD0; };
            V Sommet(float3 p : POSITION)
            {
                V o; float3 w = mul(unity_ObjectToWorld, float4(p, 1)).xyz;
                o.clip = mul(_VueDuCiel, float4(w, 1)); o.y = w.y; return o;
            }
            float Pixel(V i) : SV_Target { return i.y; }
            ENDHLSL
        }
    }
}
