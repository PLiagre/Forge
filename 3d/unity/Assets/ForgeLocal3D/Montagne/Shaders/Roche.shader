// Les rochers posés sur les falaises et les rives : la roche du sol, sur une vraie forme numérisée. La neige y tient sur les
// replats ; son occlusion vient de la forme fine, par sommet.
Shader "Forge/Montagne/Roche"
{
    Properties
    {
        [NoScaleOffset] _Couleur("Couleurs, hauteur en alpha", 2DArray) = "" {}
        [NoScaleOffset] _Relief("Normales, rugosité, occlusion", 2DArray) = "" {}
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }

        HLSLINCLUDE
        #pragma target 4.5
        #include "SolDeMontagne.hlsl"
        TEXTURE2D_ARRAY(_Couleur); SAMPLER(sampler_Couleur);
        TEXTURE2D_ARRAY(_Relief); SAMPLER(sampler_Relief);
        #include "Roche.hlsl"

        struct Entree { float3 position : POSITION; float3 normale : NORMAL; half4 etat : COLOR; };
        struct Passage { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; half4 normale : TEXCOORD1; nointerpolation float3 ecart : TEXCOORD2; };

        Passage Sommet(Entree e)
        {
            Passage o;
            o.monde = TransformObjectToWorld(e.position); o.clip = TransformWorldToHClip(o.monde);
            o.normale = half4(TransformObjectToWorldNormal(e.normale), e.etat.r);
            float3 ou = float3(UNITY_MATRIX_M._m03, UNITY_MATRIX_M._m13, UNITY_MATRIX_M._m23);
            o.ecart = frac(ou * float3(0.317, 0.139, 0.211)) * 37;
            return o;
        }
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Pixel
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #pragma multi_compile_fragment _ _SCREEN_SPACE_OCCLUSION
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            #pragma multi_compile _ _FORWARD_PLUS

            half4 Pixel(Passage i) : SV_Target
            {
                FondreLeNiveau(i.clip);
                half3 n = normalize(i.normale.xyz); float3 p = i.monde;
                Paroi r = LireLaRoche(p, n, i.ecart);
                half abri = smoothstep(0.25, 0.75, i.normale.w); // un creux profond ne reçoit ni neige ni pluie
                Matiere m = (Matiere)0;
                m.couleur = r.couleur * lerp(0.45, 1, i.normale.w); m.normale = r.normale; m.rugosite = r.rugosite; m.occlusion = r.creux * lerp(0.35, 1, i.normale.w);
                half exposition = Exposition(p + float3(0, 1.2, 0), 0.5) * abri;
                half couvre = CouvertureDeNeige(p, n.y, r.normale.y, 1 - r.hauteur, 1, exposition);
                Enneiger(m, p, n, couvre, exposition, 1);
                return half4(Eclairer(m, p, i.clip, Ouverture(p, n)), 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ZWrite On ZTest LEqual ColorMask 0
            HLSLPROGRAM
            #pragma vertex SommetOmbre
            #pragma fragment Rien
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"
            float3 _LightDirection;
            float4 SommetOmbre(Entree e) : SV_POSITION { return ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(TransformObjectToWorld(e.position), TransformObjectToWorldNormal(e.normale), _LightDirection))); }
            half4 Rien(float4 clip : SV_POSITION) : SV_Target { FondreLeNiveau(clip); return 0; }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On ColorMask R
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Profondeur
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            half Profondeur(Passage i) : SV_Target { FondreLeNiveau(i.clip); return i.clip.z; }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            ZWrite On
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Normale
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            half4 Normale(Passage i) : SV_Target { FondreLeNiveau(i.clip); return half4(normalize(i.normale.xyz), 0); }
            ENDHLSL
        }
    }
}
