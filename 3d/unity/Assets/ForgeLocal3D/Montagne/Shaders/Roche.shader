// Les falaises taillées et les rochers posés : la roche du sol. La neige y tient sur les replats ; son occlusion vient de la forme fine,
// par sommet. Sur une falaise, l'herbe et la terre prennent les vires, et chaque bloc a sa teinte.
Shader "Forge/Montagne/Roche"
{
    Properties
    {
        [NoScaleOffset] _Couleur("Couleurs, hauteur en alpha", 2DArray) = "" {}
        [NoScaleOffset] _Relief("Normales, rugosité, occlusion", 2DArray) = "" {}
        _Vire("Une falaise : l'herbe tient sur ses replats", Float) = 0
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
        #define NEIGE 0
        #define TERRE 1
        #define PRE 3
        #define HERBE_SECHE 4
        #define GRAVIER 9
        CBUFFER_START(UnityPerMaterial)
        float _Vire;
        CBUFFER_END

        struct Entree { float3 position : POSITION; float3 normale : NORMAL; half4 etat : COLOR; };
        struct Passage { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; half4 normale : TEXCOORD1; nointerpolation float3 ecart : TEXCOORD2; half2 etat : TEXCOORD3; }; // la part de roche ; la teinte du bloc

        Passage Sommet(Entree e)
        {
            Passage o;
            o.monde = TransformObjectToWorld(e.position); o.clip = TransformWorldToHClip(o.monde);
            o.normale = half4(TransformObjectToWorldNormal(e.normale), e.etat.r); o.etat = lerp(half2(1, 0.5), e.etat.gb, _Vire);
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
                m.couleur = r.couleur * lerp(0.62, 1.12, i.normale.w) * lerp(0.84, 1.16, i.etat.y); m.normale = r.normale; m.rugosite = r.rugosite; m.occlusion = r.creux * lerp(0.4, 1, i.normale.w);
                [branch] if (_Vire > 0.5)
                {
                    // Le caillou s'arrête sur ce qui penche peu, la terre et l'herbe sur ce qui est plat ; au bord, le pré gagne la roche.
                    half4 large = Bruit(p.xz, 17), moyen = Bruit(p.xz, 4.3); half plat = n.y + (moyen.g - 0.5) * 0.24 + (r.hauteur - 0.5) * 0.12 + 0.25 * (1 - smoothstep(0.1, 0.55, i.etat.x));
                    half eboulis = smoothstep(0.5, 0.68, plat), herbe = smoothstep(0.7, 0.82, plat + (large.b - 0.5) * 0.2) * smoothstep(0.35, 0.7, i.normale.w);
                    [branch] if (eboulis > 0.01)
                    {
                        float kg = _SolCouches[GRAVIER].x, kt = _SolCouches[TERRE].x; half4 g = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, p.xz * kg, GRAVIER), t = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, p.xz * kt, TERRE), rg = SAMPLE_TEXTURE2D_ARRAY(_Relief, sampler_Relief, p.xz * kg, GRAVIER);
                        half3 sol = lerp(g.rgb * half3(0.95, 0.95, 0.93), t.rgb, smoothstep(0.4, 0.65, large.r + (g.a - 0.5) * 0.3));
                        m.couleur = lerp(m.couleur, sol * lerp(0.6, 1.05, i.normale.w), eboulis); m.normale = normalize(lerp(m.normale, n + half3(rg.x * 2 - 1, 0, rg.y * 2 - 1), eboulis)); m.rugosite = lerp(m.rugosite, 0.94, eboulis);
                    }
                    [branch] if (herbe > 0.01)
                    {
                        float k = _SolCouches[PRE].x; half4 h = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, p.xz * k, PRE), rh = SAMPLE_TEXTURE2D_ARRAY(_Relief, sampler_Relief, p.xz * k, PRE); h.rgb *= _SolCouches[PRE].y > 2.01 ? _SolCouches[PRE].y : 1;
                        half3 pre = h.rgb * TeinteDeLHerbe(saturate(VerdeurIci(large, moyen) - 0.28), 0.5) * lerp(0.7, 1.3, moyen.b);
                        m.couleur = lerp(m.couleur, pre, herbe); m.normale = normalize(lerp(m.normale, n + half3(rh.x * 2 - 1, 0, rh.y * 2 - 1) * 0.8, herbe)); m.rugosite = lerp(m.rugosite, 1, herbe);
                    }
                }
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
