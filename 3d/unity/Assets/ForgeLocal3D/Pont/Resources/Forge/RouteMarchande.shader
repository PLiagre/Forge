// Les routes des marchands sur la carte (`RoutesDesMarchands`) : des rubans couchés sur le sol, dont la largeur se compte en pixels, de loin comme de près. Le maillage n'en
// porte que le milieu : chaque sommet s'en écarte ici, le long de son travers, et se pose sur le sol dessiné. Une première passe tire l'encre du bord pour toutes les routes,
// une seconde leur couleur par-dessus : là où deux routes se joignent, aucun bord ne coupe l'autre. En mer, la route est en tirets, assez longs pour se lire à toute distance.
// Elles se peignent après le terrain et les noms imprimés sur lui, et avant les villes, les bourgs et les armées, qui passent devant elles. Une route se compte plus près de la
// caméra qu'elle n'est, de `AVANCE_KM` : un versant qui monte à côté d'elle ne la coupe pas.
Shader "Forge/RouteMarchande"
{
    Properties
    {
        [MainColor] _Teinte("Teinte de la route", Color) = (0.82, 0.69, 0.38, 1)
        _Encre("Encre de ses bords", Color) = (0.19, 0.16, 0.13, 1)
        _Bord("Largeur du bord, en pixels", Float) = 1.4
        _Tiret("Un tiret et son vide, en pixels au moins", Float) = 18
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry-3" "IgnoreProjector" = "True" }
        Cull Off ZWrite Off ZTest LEqual Blend SrcAlpha OneMinusSrcAlpha
        HLSLINCLUDE
        #pragma target 4.5
        #include "../../Shaders/Terre.hlsl"
        CBUFFER_START(UnityPerMaterial)
            float4 _Teinte, _Encre; float _Bord, _Tiret;
        CBUFFER_END
        // `n` : le travers, un peu plus long dans un tournant ; `uv` : le côté, de -1 à 1, le chemin fait en km, la demi-largeur en pixels, et 1 en mer.
        struct A { float3 p : POSITION; float3 n : NORMAL; float4 uv : TEXCOORD0; };
        struct V { float4 clip : SV_POSITION; float4 uv : TEXCOORD0; };
        // Les largeurs se comptent sur un écran de cette hauteur, et suivent celle du vrai.
        static const float HAUTEUR_KM = 0.5, AVANCE_KM = 8.0, ECRAN_DE_REFERENCE_PX = 1080.0, PART_DU_TIRET = 0.31;

        V Coucher(A a, float bord)
        {
            V o; float3 ici = TransformObjectToWorld(a.p); ici.y = max(AltitudeDuSol(ici.xz), 0.0) * _TerreVue.z + HAUTEUR_KM;
            float loin = -TransformWorldToView(ici).z, pixel = (unity_OrthoParams.w > 0.5 ? 2.0 * unity_OrthoParams.y : 2.0 * max(loin, 0.0) / abs(UNITY_MATRIX_P._m11)) / ECRAN_DE_REFERENCE_PX, demi = a.uv.z + bord;
            ici.xz += mul((float3x3)GetObjectToWorldMatrix(), a.n).xz * demi * pixel; float3 vue = TransformWorldToView(ici); o.clip = TransformWViewToHClip(vue);
            float4 devant = TransformWViewToHClip(float3(vue.xy, min(vue.z + AVANCE_KM, -1.01 * _ProjectionParams.y))); o.clip.z = devant.z / devant.w * o.clip.w; o.uv = float4(a.uv.xy, demi, a.uv.w); return o;
        }
        // Ce que la route couvre d'un pixel : son bord fondu, et ses tirets en mer, dont la longueur double quand la vue s'éloigne de moitié.
        float Couvre(V i, float bord)
        {
            float couvre = saturate((1.0 - abs(i.uv.x)) / max(fwidth(i.uv.x), 1e-5) + 0.5); if (i.uv.w < 0.5) return couvre;
            float pixel = max(_TerreVue.x, 1e-6), pas = exp2(ceil(log2(_Tiret * pixel))), t = abs(frac(i.uv.y / pas) - 0.5) * pas; return couvre * saturate((PART_DU_TIRET * pas + bord * pixel - t) / max(fwidth(i.uv.y), 1e-5) + 0.5);
        }
        ENDHLSL
        Pass
        {
            Name "Bord" Tags { "LightMode" = "SRPDefaultUnlit" }
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            V Vert(A a) { return Coucher(a, _Bord); }
            half4 Frag(V i) : SV_Target { return half4(_Encre.rgb, _Encre.a * Couvre(i, _Bord)); }
            ENDHLSL
        }
        Pass
        {
            Name "Route" Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            V Vert(A a) { return Coucher(a, 0.0); }
            // Un peu bombée d'un bord à l'autre.
            half4 Frag(V i) : SV_Target { return half4(_Teinte.rgb * (1.08 - 0.26 * i.uv.x * i.uv.x), Couvre(i, 0.0)); }
            ENDHLSL
        }
    }
}
