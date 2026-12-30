// Les soldats : un même corps, armes comprises, dessiné pour des milliers d'hommes à la fois. Chacun dit sa place, son geste et ses teintes ;
// le fer y brille, l'écu y porte les armes de son pays. Aucun n'a d'objet à lui.
Shader "Forge/Bataille/Soldats"
{
    Properties
    {
        [NoScaleOffset] _Couleur("Couleur", 2D) = "gray" {}
        [NoScaleOffset] _Relief("Normale, rugosité, occlusion", 2D) = "bump" {}
        [NoScaleOffset] _Etoffes("Livrée, second drap, chausses, métal", 2D) = "black" {}
        [NoScaleOffset] _Gestes("Gestes cuits", 2D) = "black" {}
        [NoScaleOffset] _Armes("Armes des pays", 2DArray) = "" {}
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }

        HLSLINCLUDE
        #pragma target 4.5
        #include "Soldats.hlsl"

        TEXTURE2D(_Couleur); SAMPLER(sampler_Couleur);
        TEXTURE2D(_Relief); SAMPLER(sampler_Relief);
        TEXTURE2D(_Etoffes); SAMPLER(sampler_Etoffes);
        TEXTURE2D_ARRAY(_Armes); SAMPLER(sampler_Armes);
        struct Entree
        {
            float3 position : POSITION;
            float3 normale : NORMAL;
            float4 tangente : TANGENT;
            float2 uv : TEXCOORD0;
            half4 os : TEXCOORD1;
            half4 poids : TEXCOORD2;
            uint rang : SV_InstanceID;
        };
        struct Passage
        {
            float4 clip : SV_POSITION;
            float3 monde : TEXCOORD0;
            half3 normale : TEXCOORD1;
            half4 tangente : TEXCOORD2;
            float3 uv : TEXCOORD3; // l'atlas, ou l'écu quand u passe 2 ; la hauteur sur le corps au repos
            nointerpolation uint rang : TEXCOORD4;
            nointerpolation half fondu : TEXCOORD5;
        };
        Passage Poser(Entree e, out float3 n, out float3 t)
        {
            Passage o = (Passage)0; Montre v = _Montres[e.rang + (uint)_PremierMontre]; o.rang = v.rang; o.fondu = v.fondu;
            Placer(_Soldats[v.rang], e.position, e.normale, e.tangente.xyz, (uint4)(e.os * 255 + 0.5), e.poids, o.monde, n, t); o.normale = n; return o;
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
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile _ _FORWARD_PLUS

            Passage Sommet(Entree e)
            {
                float3 n, t; Passage o = Poser(e, n, t); o.clip = TransformWorldToHClip(o.monde); o.tangente = half4(t, e.tangente.w); o.uv = float3(e.uv, e.position.y); return o;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                Fondre(i.fondu, i.clip); Soldat q = _Soldats[i.rang]; bool ecu = i.uv.x > 1.5;
                half4 image = SAMPLE_TEXTURE2D(_Couleur, sampler_Couleur, i.uv.xy), relief = SAMPLE_TEXTURE2D(_Relief, sampler_Relief, i.uv.xy), etoffe = SAMPLE_TEXTURE2D(_Etoffes, sampler_Etoffes, i.uv.xy);
                half4 armes = SAMPLE_TEXTURE2D_ARRAY(_Armes, sampler_Armes, float2(i.uv.x - 2, i.uv.y), q.marque.x);
                half3 nGrand = normalize(i.normale), t = normalize(i.tangente.xyz - nGrand * dot(i.tangente.xyz, nGrand)), b = cross(nGrand, t) * i.tangente.w;
                half3 fin = half3(relief.xy * 2 - 1, 0); fin.z = sqrt(saturate(1 - dot(fin.xy, fin.xy))); if (ecu) { fin = half3(0, 0, 1); etoffe = 0; relief = half4(0.5, 0.5, 0.55, 1); }
                half4 grain = Bruit(i.uv.xy * 3 + q.chausses.w * 7, 1);

                Matiere m = (Matiere)0; m.normale = normalize(t * fin.x + b * fin.y + nGrand * fin.z); half metal = etoffe.a; m.metal = metal * 0.6;
                m.rugosite = lerp(0.62 + 0.38 * relief.z, clamp(relief.z, 0.2, 0.75), metal); m.occlusion = lerp(0.35, 1, relief.w);
                m.couleur = image.rgb * (1 + etoffe.r * (q.livree.rgb - 1)) * (1 + etoffe.g * (q.drap.rgb - 1)) * (1 + etoffe.b * (q.chausses.rgb - 1));
                // Le fer forgé n'est pas un miroir : il garde son gris, un peu chaud, sous le bleu du ciel qu'il renvoie.
                m.couleur *= lerp(1, half3(1.04, 0.98, 0.88), metal);
                // Un écu peint a pris des coups : la peinture s'écaille sur le bois, davantage sur les uns que sur les autres.
                if (ecu) { half usure = smoothstep(0.62, 0.8, grain.b * 0.6 + grain.g * 0.4 + 0.12 * q.chausses.w); m.couleur = lerp(armes.rgb * lerp(0.72, 0.95, grain.r), half3(0.16, 0.115, 0.075), usure * 0.8); }
                half3 oeil = GetWorldSpaceNormalizeViewDir(i.monde); m.normale = normalize(m.normale + oeil * max(0, 0.18 - dot(m.normale, oeil)));
                // Chacun a sa peau, du pâle au hâlé ; ce que rien ne teint et qui n'est pas de fer.
                half peau = saturate(1 - etoffe.r - etoffe.g - etoffe.b - metal) * (ecu ? 0 : 1); m.couleur *= lerp(1, lerp(half3(0.82, 0.77, 0.71), half3(1.08, 1.08, 1.10), frac(q.chausses.w * 7.31)), peau);

                // La boue monte des pieds, davantage quand le sol est détrempé ; le sang tache qui est tombé.
                half boue = max(0, q.livree.w) * saturate(1 - i.uv.z / (0.24 + 0.55 * grain.g)) * (0.55 + 0.45 * grain.r) * (0.5 + 0.5 * _MontSaison.x), sang = q.drap.w * smoothstep(0.50, 0.66, grain.r * 0.55 + grain.g * 0.45) * smoothstep(0.5, 0.9, i.uv.z);
                m.couleur = lerp(m.couleur, half3(0.085, 0.066, 0.048), boue); m.couleur = lerp(m.couleur, half3(0.09, 0.008, 0.006), sang * 0.85); m.metal *= 1 - max(boue, sang); m.rugosite = lerp(m.rugosite, 0.9, boue); m.couleur *= lerp(0.88, 1.1, grain.b);

                half exposition = Exposition(i.monde, grain.r), neige = CouvertureDeNeige(i.monde, nGrand.y, m.normale.y, grain.g, 0.42, exposition) * 0.3;
                Enneiger(m, i.monde, nGrand, neige, exposition, 1); m.plancher = lerp(0.24, 0.4, peau);
                // Une troupe choisie se détache par un liseré d'or, sur ses bords seulement.
                m.emission += half3(1.0, 0.72, 0.28) * (q.marque.w * pow(1 - saturate(dot(nGrand, oeil)), 2.2) * 0.9);
                return half4(Eclairer(m, i.monde, i.clip, Ouverture(i.monde, nGrand)), 1);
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
            float3 _LightDirection;
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"
            Passage SommetOmbre(Entree e) { float3 n, t; Passage o = Poser(e, n, t); o.clip = ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(o.monde, n, _LightDirection))); return o; }
            half4 Rien(Passage i) : SV_Target { return 0; }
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
            Passage SommetProfond(Entree e) { float3 n, t; Passage o = Poser(e, n, t); o.clip = TransformWorldToHClip(o.monde); return o; }
            half Profondeur(Passage i) : SV_Target { Fondre(i.fondu, i.clip); return i.clip.z; }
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
            Passage SommetNormal(Entree e) { float3 n, t; Passage o = Poser(e, n, t); o.clip = TransformWorldToHClip(o.monde); return o; }
            half4 Normale(Passage i) : SV_Target { Fondre(i.fondu, i.clip); return half4(normalize(i.normale), 0); }
            ENDHLSL
        }
    }
}
