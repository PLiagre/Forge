// Tout le bâti de la ville de montagne : un maillage fondu par bâtiment, un seul matériau. Chaque sommet dit sa matière
// (le rang dans deux tableaux de textures), sa teinte, son usure, sa hauteur au-dessus du sol (`SommetDuBati`).
Shader "Forge/Montagne/Bati"
{
    Properties
    {
        [NoScaleOffset] _Couleur("Couleurs, hauteur en alpha", 2DArray) = "" {}
        [NoScaleOffset] _Relief("Normales, rugosité, occlusion", 2DArray) = "" {}
        _RangDuVerre("Rang du verre", Float) = 13
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }

        HLSLINCLUDE
        #pragma target 4.5
        #include "Montagne.hlsl"
        // Deux niveaux de détail se fondent par un tamis qui change à chaque image : l'anticrénelage temporel en fait une
        // vraie transparence, sans trame visible.
        #if defined(LOD_FADE_CROSSFADE)
        float _MontImage;
        void FondreLeNiveau(float4 ecran) { float g = InterleavedGradientNoise(ecran.xy, _MontImage); clip(unity_LODFade.x > 0 ? unity_LODFade.x - g : unity_LODFade.x + g); }
        #endif

        TEXTURE2D_ARRAY(_Couleur); SAMPLER(sampler_Couleur);
        TEXTURE2D_ARRAY(_Relief); SAMPLER(sampler_Relief);
        float4 _BatiCouches[32]; // un sur la taille du carreau ; gain de la couleur ; neige retenue ; part du second tirage
        CBUFFER_START(UnityPerMaterial)
        float _RangDuVerre;
        CBUFFER_END

        struct Entree
        {
            float3 position : POSITION;
            half4 normale : NORMAL;
            half4 teinte : COLOR;
            float2 uv : TEXCOORD0;
            half4 etat : TEXCOORD1;
            half4 lieu : TEXCOORD2;
            UNITY_VERTEX_INPUT_INSTANCE_ID
        };
        struct Passage
        {
            float4 clip : SV_POSITION;
            float3 monde : TEXCOORD0;
            half3 normale : TEXCOORD1;
            half4 teinte : TEXCOORD2;
            float3 uv : TEXCOORD3;               // en mètres ; hauteur au-dessus du sol
            nointerpolation half4 etat : TEXCOORD4;
            nointerpolation half2 lieu : TEXCOORD5;
            UNITY_VERTEX_INPUT_INSTANCE_ID
            UNITY_VERTEX_OUTPUT_STEREO
        };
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
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile _ _FORWARD_PLUS
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            #pragma multi_compile_instancing

            Passage Sommet(Entree e)
            {
                Passage o = (Passage)0;
                UNITY_SETUP_INSTANCE_ID(e);
                UNITY_TRANSFER_INSTANCE_ID(e, o);
                o.monde = TransformObjectToWorld(e.position);
                o.clip = TransformWorldToHClip(o.monde);
                o.normale = TransformObjectToWorldNormal(e.normale.xyz);
                o.teinte = half4(SRGBToLinear(e.teinte.rgb), e.teinte.a);
                o.uv = float3(e.uv, e.lieu.x * 10);
                o.etat = e.etat;
                o.lieu = e.lieu.yz;
                return o;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i);
                #if defined(LOD_FADE_CROSSFADE)
                FondreLeNiveau(i.clip);
                #endif
                uint c = (uint)(i.etat.x * 255 + 0.5);
                float4 r = _BatiCouches[c];
                float2 uv = i.uv.xy * r.x;
                half4 image = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, uv, c);
                half4 relief = SAMPLE_TEXTURE2D_ARRAY(_Relief, sampler_Relief, uv, c);
                [branch] if (abs(r.w) > 0.01)
                {
                    float2 uv2 = (r.w > 0 ? uv.yx : uv) * 0.43 + i.lieu.x * 5.3;
                    half4 autre = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, uv2, c);
                    image.rgb = lerp(image.rgb, autre.rgb, abs(r.w));
                }
                half variation = i.etat.y, usure = i.etat.z, interieur = i.etat.w, hauteur = i.uv.z;
                half3 nGrand = normalize(i.normale);

                Matiere m = (Matiere)0;
                m.couleur = image.rgb * r.y * i.teinte.rgb * lerp(0.8, 1.2, variation);
                m.normale = NormaleDeTexture(relief.xy, nGrand, i.monde, uv, 1.0);
                m.rugosite = 0.4 + 0.6 * relief.z; // rien ici n'est verni
                m.occlusion = relief.w * (0.3 + 0.7 * i.teinte.a); // l'ombre d'un contact n'est jamais noire

                // L'âge : des nuages lents, la terre qui rejaillit au pied des murs, les coulures sous les saillies, les
                // arêtes que les mains et le vent ont blanchies.
                float2 plan = PlanDuMur(i.monde) + i.lieu.x * 37;
                half4 nuage = Bruit(plan, 9), grain = Bruit(plan, 1.9);
                half vertical = saturate(1 - abs(nGrand.y) * 1.6);
                m.couleur *= lerp(0.78, 1.12, nuage.r * 0.65 + nuage.g * 0.35);
                half pied = saturate(1 - hauteur / (0.5 + 0.9 * nuage.g)) * vertical;
                m.couleur = lerp(m.couleur, m.couleur * half3(0.50, 0.43, 0.36), pied * (0.45 + 0.55 * grain.g));
                half coulure = Bruit(float2(plan.x * 1.0, plan.y * 0.06), 3.1).g;
                m.couleur *= 1 - 0.3 * vertical * smoothstep(0.55, 0.85, coulure) * (1 - i.teinte.a * 0.6);
                m.couleur = lerp(m.couleur, m.couleur * 1.4 + 0.008, usure * smoothstep(0.35, 0.75, grain.g) * 0.7);

                half exposition = Exposition(i.monde, grain.r);
                half neige = CouvertureDeNeige(i.monde, nGrand.y, m.normale.y, 1 - image.a, r.z * smoothstep(0.3, 0.62, i.teinte.a), exposition); // rien ne tient au fond d'un joint
                // Une vitre s'éclaire du dedans, selon l'heure et la maison ; le fond d'une échoppe aussi, plus doucement.
                bool verre = c == (uint)_RangDuVerre;
                half feu = frac(variation * 7.13 + i.lieu.x * 3.7);
                // Une pièce éclairée ne l'est pas également : la lumière vient d'un foyer, plus bas et d'un côté.
                half lueur = 0.45 + 0.9 * Bruit(i.uv.xy + variation * 5, 1.9).r;
                half allume = verre ? smoothstep(0.42, 0.6, feu) * image.a * (0.35 + 0.9 * feu) * lueur : i.teinte.a * i.teinte.a * lueur;
                m.emission = interieur * _MontSaison.w * allume * (verre ? lerp(half3(3.0, 1.15, 0.28), half3(3.0, 1.55, 0.6), variation) : m.couleur * half3(1.7, 1.05, 0.6));
                if (verre) m.rugosite = relief.z;
                Enneiger(m, i.monde, nGrand, neige, exposition, relief.w * lerp(0.86, 1, variation));
                half ouverture = Ouverture(i.monde, nGrand) * (1 - 0.75 * interieur * !verre);
                return half4(Eclairer(m, i.monde, i.clip, ouverture), 1);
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
            #pragma multi_compile_instancing
            float3 _LightDirection;
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"
            Passage SommetOmbre(Entree e)
            {
                Passage o = (Passage)0;
                UNITY_SETUP_INSTANCE_ID(e);
                UNITY_TRANSFER_INSTANCE_ID(e, o);
                o.clip = ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(TransformObjectToWorld(e.position), TransformObjectToWorldNormal(e.normale.xyz), _LightDirection)));
                return o;
            }
            half4 Rien(Passage i) : SV_Target
            {
                #if defined(LOD_FADE_CROSSFADE)
                UNITY_SETUP_INSTANCE_ID(i);
                FondreLeNiveau(i.clip);
                #endif
                return 0;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On ColorMask R
            HLSLPROGRAM
            #pragma vertex SommetProfond
            #pragma fragment Profondeur
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            #pragma multi_compile_instancing
            Passage SommetProfond(Entree e)
            {
                Passage o = (Passage)0;
                UNITY_SETUP_INSTANCE_ID(e);
                UNITY_TRANSFER_INSTANCE_ID(e, o);
                o.clip = TransformObjectToHClip(e.position);
                return o;
            }
            half Profondeur(Passage i) : SV_Target
            {
                #if defined(LOD_FADE_CROSSFADE)
                UNITY_SETUP_INSTANCE_ID(i);
                FondreLeNiveau(i.clip);
                #endif
                return i.clip.z;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            ZWrite On
            HLSLPROGRAM
            #pragma vertex SommetNormal
            #pragma fragment Normale
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            #pragma multi_compile_instancing
            Passage SommetNormal(Entree e)
            {
                Passage o = (Passage)0;
                UNITY_SETUP_INSTANCE_ID(e);
                UNITY_TRANSFER_INSTANCE_ID(e, o);
                o.clip = TransformObjectToHClip(e.position);
                o.normale = TransformObjectToWorldNormal(e.normale.xyz);
                return o;
            }
            half4 Normale(Passage i) : SV_Target
            {
                #if defined(LOD_FADE_CROSSFADE)
                UNITY_SETUP_INSTANCE_ID(i);
                FondreLeNiveau(i.clip);
                #endif
                return half4(normalize(i.normale), 0);
            }
            ENDHLSL
        }
    }
}
