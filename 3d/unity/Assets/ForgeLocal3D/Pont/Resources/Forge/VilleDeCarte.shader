// Une ville en miniature, ou l'écu de son pays (`VignettesDeCarte`) : une image debout face à la caméra, sans inclinaison, le pied à la place de son transform, qui
// en donne aussi le côté en km. Elle se dessine après le sol, la plume, les noms des pays et les arbres, qu'elle couvre, et avant les armées, qui la couvrent.
// Les dessins des armées (`TroupesDeCarte`) passent par ici : la moitié basse de leur planche dit, à la même place, ce qui y prend la livrée de leur pays.
Shader "Forge/VilleDeCarte"
{
    Properties
    {
        [NoScaleOffset] _MainTex("L'image", 2D) = "white" {}
        _Reste("Ce qui s'en voit", Range(0, 1)) = 1
        _Livree("La livrée", Color) = (1, 1, 1, 1)
        _Masquee("La moitié basse dit la livrée", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest-55" "IgnoreProjector" = "True" }
        Pass
        {
            Name "Ville" Tags { "LightMode" = "UniversalForward" }
            Cull Off ZWrite Off ZTest Always Blend SrcAlpha OneMinusSrcAlpha
            HLSLPROGRAM
            #pragma vertex Dresser
            #pragma fragment Peindre
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            CBUFFER_START(UnityPerMaterial)
                float4 _Livree; float _Reste, _Masquee;
            CBUFFER_END
            TEXTURE2D(_MainTex); SAMPLER(sampler_MainTex);
            struct A { float3 p : POSITION; float2 uv : TEXCOORD0; };
            struct V { float4 clip : SV_POSITION; float2 uv : TEXCOORD0; };
            V Dresser(A a)
            {
                V o; float4x4 m = GetObjectToWorldMatrix(); float cote = length(float3(m._m00, m._m10, m._m20));
                o.clip = TransformWorldToHClip(float3(m._m03, m._m13, m._m23) + cote * (a.p.x * UNITY_MATRIX_V[0].xyz + a.p.y * UNITY_MATRIX_V[1].xyz)); o.uv = a.uv; return o;
            }
            half4 Peindre(V i) : SV_Target
            {
                half4 c = SAMPLE_TEXTURE2D_BIAS(_MainTex, sampler_MainTex, i.uv, -0.7);
                if (_Masquee > 0.5) c.rgb *= lerp(1.0, _Livree.rgb, SAMPLE_TEXTURE2D_BIAS(_MainTex, sampler_MainTex, i.uv - float2(0.0, 0.5), -0.7).r);
                return half4(c.rgb, c.a * _Reste);
            }
            ENDHLSL
        }
    }
}
