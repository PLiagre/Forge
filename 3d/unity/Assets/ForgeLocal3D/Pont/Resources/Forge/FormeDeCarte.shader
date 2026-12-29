// Une petite forme posée sur la carte : le disque d'une ville, la marque d'un départ, le ruban d'une route. Sa couleur est par sommet ; un sommet d'alpha 1 est une part
// teintée, qui prend la teinte du matériau. Elle est mate : ses faces sont ombrées par la lumière de la carte, un peu chaude au soleil, un peu froide à l'ombre, et jamais
// plus sombres que `_Ombre`. Posée sur le relief lisse, elle suit ici le sol dessiné, avec ses ravins et ses buttes : d'un bloc, ou point par point pour un ruban, qui est
// peint : bombé d'un bord à l'autre, et marqué de chevrons qui vont vers son but.
// Elle se dessine après le terrain, les noms des pays imprimés sur lui et les villes en miniature, et passe devant eux. Elle se compte plus près de la caméra
// qu'elle n'est, de `AVANCE_KM` : un versant qui monte à côté d'elle ne la coupe pas, et ses faces gardent leur ordre entre elles.
Shader "Forge/FormeDeCarte"
{
    Properties
    {
        [MainColor] _Teinte("Teinte des parts teintées", Color) = (0.6, 0.3, 0.2, 1)
        _Ombre("Part de lumière d'une face à l'ombre", Range(0, 1)) = 0.5
        _Couche("Un ruban couché sur le sol", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest-50" }
        HLSLINCLUDE
        #pragma target 4.5
        #include "../../Shaders/Terre.hlsl"
        #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Color.hlsl"
        CBUFFER_START(UnityPerMaterial)
            float4 _Teinte; float _Ombre, _Couche;
        CBUFFER_END
        struct A { float3 p : POSITION; float3 n : NORMAL; float4 c : COLOR; float2 uv : TEXCOORD0; };
        struct V { float4 clip : SV_POSITION; float3 n : TEXCOORD0; float2 uv : TEXCOORD1; float4 c : COLOR; };
        static const float AVANCE_KM = 8.0;
        V Vert(A a)
        {
            V o; float3 local = TransformObjectToWorld(a.p); float4x4 m = GetObjectToWorldMatrix(); float2 pied = _Couche > 0.5 ? local.xz : float2(m._m03, m._m23), pente;
            local.y += (AltitudeDuSol(pied) - ReliefDePres(pied, pente)) * _TerreVue.z; float3 vue = TransformWorldToView(local); o.clip = TransformWViewToHClip(vue); o.n = TransformObjectToWorldNormal(a.n); o.c = a.c; o.uv = a.uv;
            float4 devant = TransformWViewToHClip(float3(vue.xy, min(vue.z + AVANCE_KM, -1.01 * _ProjectionParams.y))); o.clip.z = devant.z / devant.w * o.clip.w; return o;
        }
        ENDHLSL
        Pass
        {
            Name "Forme" Tags { "LightMode" = "UniversalForward" }
            Cull Off
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            static const float3 AU_SOLEIL = float3(1.05, 1.0, 0.93), A_L_OMBRE = float3(0.9, 0.95, 1.05);
            half4 Frag(V i) : SV_Target
            {
                // La couleur d'un sommet est écrite comme à l'écran ; celle du matériau arrive déjà dans l'espace du rendu.
                float3 propre = i.c.rgb;
                #ifndef UNITY_COLORSPACE_GAMMA
                propre = SRGBToLinear(propre);
                #endif
                float3 couleur = lerp(propre, _Teinte.rgb, step(0.5, i.c.a));
                float eclat = saturate(dot(normalize(i.n), LUMIERE) * 0.9 + 0.35);
                if (_Couche > 0.5)
                {
                    // `uv` : le travers, de -1 à 1 sur le trait, et le chemin fait, en demi-largeurs.
                    float bord = saturate(abs(i.uv.x)), chevron = frac((i.uv.y + 0.9 * bord) / 7.0), large = fwidth(i.uv.y) / 7.0; float marque = smoothstep(0.0, large, chevron) * (1.0 - smoothstep(0.26, 0.26 + large, chevron)) * saturate(2.0 - 9.0 * large);
                    return half4(couleur * (i.c.a > 0.5 ? (1.12 - 0.42 * bord * bord) * (1.0 + 0.34 * marque) : 1.0), 1.0);
                }
                return half4(couleur * lerp(_Ombre, 1.0, eclat) * lerp(A_L_OMBRE, AU_SOLEIL, eclat), 1.0);
            }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly" Tags { "LightMode" = "DepthOnly" }
            Cull Off ZWrite On ColorMask R
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Profondeur
            half Profondeur(V i) : SV_Target { return i.clip.z; }
            ENDHLSL
        }
    }
}
