// Les gens : un même corps dessiné pour beaucoup de passants à la fois. Chaque passant dit sa place, son geste et ses teintes ; ses os
// se lisent dans la texture des gestes, et le shader y plie le maillage. Aucun n'a d'objet à lui.
Shader "Forge/Montagne/Gens"
{
    Properties
    {
        [NoScaleOffset] _Couleur("Couleur", 2D) = "gray" {}
        [NoScaleOffset] _Relief("Normale, rugosité, occlusion", 2D) = "bump" {}
        [NoScaleOffset] _Etoffes("Chaperon, robe, chausses, cheveux", 2D) = "black" {}
        [NoScaleOffset] _Gestes("Gestes cuits", 2D) = "black" {}
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }

        HLSLINCLUDE
        #pragma target 4.5
        #include "Montagne.hlsl"
        #include "Gens.hlsl"

        TEXTURE2D(_Couleur); SAMPLER(sampler_Couleur);
        TEXTURE2D(_Relief); SAMPLER(sampler_Relief);
        TEXTURE2D(_Etoffes); SAMPLER(sampler_Etoffes);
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
            float3 uv : TEXCOORD3; // l'atlas ; la hauteur sur le corps au repos
            nointerpolation uint rang : TEXCOORD4;
        };

        float3x4 Plier(uint4 os, half4 poids, float4 geste)
        {
            float3x4 m = LireUnOs(os.x, geste.xyz) * poids.x;
            if (poids.y > 0.002) m += LireUnOs(os.y, geste.xyz) * poids.y;
            if (poids.z > 0.002) m += LireUnOs(os.z, geste.xyz) * poids.z;
            if (poids.w > 0.002) m += LireUnOs(os.w, geste.xyz) * poids.w;
            return m;
        }

        // Un sommet du corps dans le monde : ses os le plient, puis le passant le tourne et le pose.
        void Placer(Entree e, uint rang, out float3 p, out float3 n, out float3 t)
        {
            Passant q = _Passants[rang]; uint4 os = (uint4)(e.os * 255 + 0.5);
            float3x4 m = Plier(os, e.poids, q.geste); if (q.avant.w < 0.999) m = Plier(os, e.poids, q.avant) * (1 - q.avant.w) + m * q.avant.w;
            // Un affamé maigrit : sa peau rentre, un peu, partout où elle n'est pas sur l'os.
            p = mul(m, float4(e.position - e.normale * q.teintes[1].w * 0.012, 1)) * q.geste.w; n = mul((float3x3)m, e.normale); t = mul((float3x3)m, e.tangente.xyz);
            float3x3 r = Tourner(q.place.w); p = mul(r, p) + q.place.xyz; n = normalize(mul(r, n)); t = normalize(mul(r, t));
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
                Passage o = (Passage)0; float3 n, t; o.rang = e.rang + (uint)_Premier; Placer(e, o.rang, o.monde, n, t);
                o.clip = TransformWorldToHClip(o.monde); o.normale = n; o.tangente = half4(t, e.tangente.w); o.uv = float3(e.uv, e.position.y); return o;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                Fondre(i.rang, i.clip); Passant q = _Passants[i.rang]; half4 image = SAMPLE_TEXTURE2D(_Couleur, sampler_Couleur, i.uv.xy), relief = SAMPLE_TEXTURE2D(_Relief, sampler_Relief, i.uv.xy), etoffe = SAMPLE_TEXTURE2D(_Etoffes, sampler_Etoffes, i.uv.xy);
                half3 nGrand = normalize(i.normale), t = normalize(i.tangente.xyz - nGrand * dot(i.tangente.xyz, nGrand)), b = cross(nGrand, t) * i.tangente.w; half3 fin = half3(relief.xy * 2 - 1, 0); fin.z = sqrt(saturate(1 - dot(fin.xy, fin.xy)));

                Matiere m = (Matiere)0; m.normale = normalize(t * fin.x + b * fin.y + nGrand * fin.z); m.rugosite = 0.62 + 0.38 * relief.z; m.occlusion = lerp(0.35, 1, relief.w);
                m.couleur = image.rgb * (1 + etoffe.r * (q.teintes[0].rgb - 1)) * (1 + etoffe.g * (q.teintes[1].rgb - 1)) * (1 + etoffe.b * (q.teintes[2].rgb - 1)) * (1 + etoffe.a * (q.teintes[3].rgb - 1));
                // Un relief ne tourne jamais le dos à l'œil : au bord d'une joue ou d'une mèche, il y prendrait tout l'éclat du ciel.
                half3 oeil = GetWorldSpaceNormalizeViewDir(i.monde); m.normale = normalize(m.normale + oeil * max(0, 0.22 - dot(m.normale, oeil)));
                // Chacun a sa peau, du pâle au hâlé.
                half peau = saturate(1 - etoffe.r - etoffe.g - etoffe.b - etoffe.a); m.couleur *= lerp(1, lerp(half3(0.80, 0.74, 0.68), half3(1.10, 1.10, 1.12), frac(q.teintes[2].w * 7.31)), peau);

                // La boue des rues monte aux souliers et à l'ourlet, davantage quand le sol est détrempé.
                half4 grain = Bruit(i.uv.xy * 3 + q.teintes[2].w * 7, 1); half boue = q.teintes[0].w * saturate(1 - i.uv.z / (0.22 + 0.5 * grain.g)) * (0.55 + 0.45 * grain.r) * (0.5 + 0.5 * _MontSaison.x);
                m.couleur = lerp(m.couleur, half3(0.085, 0.066, 0.048), boue); m.couleur *= lerp(0.88, 1.1, grain.b);

                // La neige qui tombe se prend aux épaules et au chaperon ; un passant s'en secoue, il n'en garde qu'un voile.
                half exposition = Exposition(i.monde, grain.r), neige = CouvertureDeNeige(i.monde, nGrand.y, m.normale.y, grain.g, 0.42 * (etoffe.r + etoffe.g), exposition) * 0.35;
                Enneiger(m, i.monde, nGrand, neige, exposition, 1);
                // Une peau laisse passer un peu de lumière : son ombre n'est jamais dure.
                m.plancher = lerp(0.26, 0.4, peau);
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
            Passage SommetOmbre(Entree e)
            {
                Passage o = (Passage)0; float3 n, t; Placer(e, e.rang + (uint)_Premier, o.monde, n, t);
                o.clip = ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(o.monde, n, _LightDirection))); return o;
            }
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
            Passage SommetProfond(Entree e) { Passage o = (Passage)0; float3 n, t; o.rang = e.rang + (uint)_Premier; Placer(e, o.rang, o.monde, n, t); o.clip = TransformWorldToHClip(o.monde); return o; }
            half Profondeur(Passage i) : SV_Target { Fondre(i.rang, i.clip); return i.clip.z; }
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
            Passage SommetNormal(Entree e) { Passage o = (Passage)0; float3 n, t; o.rang = e.rang + (uint)_Premier; Placer(e, o.rang, o.monde, n, t); o.normale = n; o.clip = TransformWorldToHClip(o.monde); return o; }
            half4 Normale(Passage i) : SV_Target { Fondre(i.rang, i.clip); return half4(normalize(i.normale), 0); }
            ENDHLSL
        }
    }
}
