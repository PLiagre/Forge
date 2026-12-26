// Un arbre vu de près : son bois et ses cartes de feuillage, dessinés par lots (`Foret`). Une carte qui se dénude passe, point
// par point, du rameau feuillu au même rameau nu, plus bas dans la planche. La dernière passe en tire le cliché du lointain.
Shader "Forge/Montagne/Arbre"
{
    Properties
    {
        [NoScaleOffset] _Planche("Rameaux, découpe en alpha", 2D) = "white" {}
        [NoScaleOffset] _Relief("Normales des rameaux", 2D) = "bump" {}
    }
    SubShader
    {
        Tags { "RenderType" = "TransparentCutout" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest" }
        Cull Off

        HLSLINCLUDE
        #pragma target 4.5
        #include "Feuillage.hlsl"
        TEXTURE2D(_Planche); SAMPLER(sampler_Planche);
        TEXTURE2D(_Relief);
        float4 _Planche_TexelSize;
        float _Premier;

        struct Entree
        {
            float3 position : POSITION;
            float3 normale : NORMAL;
            half4 etat : COLOR;      // lumière, hasard de la carte, souplesse, genre
            float2 uv : TEXCOORD0;
            float2 nu : TEXCOORD1;
            uint rang : SV_InstanceID;
        };
        struct Passage
        {
            float4 clip : SV_POSITION;
            float3 monde : TEXCOORD0;
            half3 normale : TEXCOORD1;
            half4 etat : TEXCOORD2;
            float4 uv : TEXCOORD3;                     // rameau, puis de combien descendre pour le rameau nu, hauteur
            nointerpolation float3 arbre : TEXCOORD4;  // hasard, essence, fondu
            half jour : TEXCOORD5;                     // la lumière que le bois laisse à cette hauteur
        };

        Passage Planter(Entree e)
        {
            Passage o;
            ArbrePlante a = _Arbres[(uint)_Premier + e.rang];
            float3 p = Balancer(e.position, e.etat.b, Hasard(a)) * a.taille;
            o.monde = a.ou + Tourner(p, a.tour);
            o.normale = Tourner(e.normale, a.tour);
            o.etat = e.etat;
            o.uv = float4(e.uv, e.nu.x * 0.25, e.position.y);
            float essence = floor(a.marque);
            o.arbre = float3(Hasard(a), essence, (a.marque - essence) * 4 - 1);
            o.jour = JourDuBois(saturate(e.position.y / max(1, _EssenceForme[(uint)essence].x * 2)), Serre(a));
            o.clip = TransformWorldToHClip(o.monde);
            return o;
        }

        // La couleur et la découpe d'un point : une feuille tient ou tombe selon le hasard de sa carte et de sa place.
        half4 Rameau(Passage i, out float2 uv, out half seuil)
        {
            uv = i.uv.xy;
            float2 bloc = floor(uv * 512) / 512;
            half chute = frac(sin(dot(bloc, float2(127.1, 311.7)) + i.etat.g * 43.7) * 4375.5);
            if (i.etat.a > 0.25 && i.etat.a < 0.75 && chute * 0.7 + i.etat.g * 0.3 >= _MontArbres.x * lerp(0.85, 1.15, i.arbre.x)) uv.y -= i.uv.z;
            half4 c = SAMPLE_TEXTURE2D(_Planche, sampler_Planche, uv);
            if (i.etat.a < 0.1) c.a = 1;
            float niveau = max(0, 0.5 * log2(max(dot(ddx(i.uv.xy), ddx(i.uv.xy)), dot(ddy(i.uv.xy), ddy(i.uv.xy))) * _Planche_TexelSize.z * _Planche_TexelSize.z));
            seuil = Seuil(i.clip, niveau, 0.42);
            c.a *= 1 + niveau * 0.16;
            // Une carte lointaine garde le grain de ses feuilles.
            c.rgb *= lerp(1, 0.62 + 0.76 * Bruit(i.monde.xz + i.monde.y * float2(0.7, -0.5), 3.4).a, saturate(niveau * 0.6 - 0.2));
            return c;
        }
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Planter
            #pragma fragment Pixel
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            half4 Pixel(Passage i, bool devant : SV_IsFrontFace) : SV_Target
            {
                Tamiser(i.clip, i.arbre.z);
                float2 uv; half seuil; half4 c = Rameau(i, uv, seuil);
                clip(c.a - seuil);
                half3 n = normalize(i.normale);
                half2 r = SAMPLE_TEXTURE2D(_Relief, sampler_Planche, uv).xy;
                n = NormaleDeTexture(r, n, i.monde, i.uv.xy, i.etat.a < 0.1 ? 1.0 : 0.65);
                half3 couleur = Saisonner(c.rgb, i.arbre.x, (uint)i.arbre.y, i.etat.g) * lerp(0.85, 1.15, i.etat.g);
                // Sur le bois, la neige suit la branche et non le dessin de son écorce.
                bool bois = i.etat.a < 0.1;
                Blanchir(couleur, bois ? normalize(i.normale) - half3(0, 0.25, 0) : n, i.monde, i.arbre.x, i.etat.r * i.jour, (bois ? 0.25 : 1) * i.jour);
                half ombre = MainLightRealtimeShadow(TransformWorldToShadowCoord(i.monde));
                return half4(EclairerFeuillage(Palir(couleur) * lerp(0.4, 1, i.jour), n, i.monde, i.etat.r * i.jour, ombre), 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ColorMask 0
            HLSLPROGRAM
            #pragma vertex SommetOmbre
            #pragma fragment Rien
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"
            float3 _LightDirection;
            Passage SommetOmbre(Entree e)
            {
                Passage o = Planter(e);
                o.clip = ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(o.monde, o.normale * 0.2, _LightDirection)));
                return o;
            }
            half4 Rien(Passage i) : SV_Target { float2 uv; half seuil; half a = Rameau(i, uv, seuil).a; clip(a - 0.42); return 0; }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ColorMask R
            HLSLPROGRAM
            #pragma vertex Planter
            #pragma fragment Profondeur
            half Profondeur(Passage i) : SV_Target { Tamiser(i.clip, i.arbre.z); float2 uv; half seuil; half a = Rameau(i, uv, seuil).a; clip(a - seuil); return i.clip.z; }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            HLSLPROGRAM
            #pragma vertex Planter
            #pragma fragment Normale
            half4 Normale(Passage i) : SV_Target { Tamiser(i.clip, i.arbre.z); float2 uv; half seuil; half a = Rameau(i, uv, seuil).a; clip(a - seuil); return half4(normalize(i.normale), 0); }
            ENDHLSL
        }

        Pass
        {
            // Le cliché : la couleur nue et la découpe, puis la normale de l'arbre et la lumière qui entre dans sa couronne.
            Name "Cliche"
            Tags { "LightMode" = "Cliche" }
            HLSLPROGRAM
            #pragma vertex SommetDuCliche
            #pragma fragment Cliche
            float4x4 _VueDuCliche;
            float _FeuillesDuCliche;
            Passage SommetDuCliche(Entree e)
            {
                Passage o = (Passage)0;
                o.monde = e.position; o.normale = e.normale; o.etat = e.etat;
                o.uv = float4(e.uv, e.nu.x * 0.25, 0);
                o.clip = mul(_VueDuCliche, float4(e.position, 1));
                return o;
            }
            struct Sortie { half4 couleur : SV_Target0; half4 normale : SV_Target1; };
            Sortie Cliche(Passage i)
            {
                float2 uv = i.uv.xy;
                if (i.etat.a > 0.25 && i.etat.a < 0.75 && _FeuillesDuCliche < 0.5) uv.y -= i.uv.z;
                half4 c = SAMPLE_TEXTURE2D(_Planche, sampler_Planche, uv);
                if (i.etat.a < 0.1) c.a = 1;
                clip(c.a - 0.3);
                Sortie s;
                s.couleur = half4(c.rgb * lerp(0.85, 1.15, i.etat.g), 1);
                s.normale = half4(normalize(i.normale) * 0.5 + 0.5, i.etat.r);
                return s;
            }
            ENDHLSL
        }
    }
}
