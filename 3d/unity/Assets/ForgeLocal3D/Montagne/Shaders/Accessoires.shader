// Ce que les gens tiennent en main ou portent sur l'épaule : une pièce du kit, qu'un seul os de son porteur emmène. Elle a les matières
// du bâti ; son porteur se lit dans le même tampon que lui.
Shader "Forge/Montagne/Accessoires"
{
    Properties
    {
        [NoScaleOffset] _Couleur("Couleurs, hauteur en alpha", 2DArray) = "" {}
        [NoScaleOffset] _Relief("Normales, rugosité, occlusion", 2DArray) = "" {}
        [NoScaleOffset] _Gestes("Gestes cuits", 2D) = "black" {}
        _RangDesCouleurs("Rang des étoffes et des denrées", Float) = 16
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }

        HLSLINCLUDE
        #pragma target 4.5
        #include "Montagne.hlsl"
        #include "Gens.hlsl"

        TEXTURE2D_ARRAY(_Couleur); SAMPLER(sampler_Couleur);
        TEXTURE2D_ARRAY(_Relief); SAMPLER(sampler_Relief);
        float4 _BatiCouches[32]; // un sur la taille du carreau ; gain de la couleur ; neige retenue
        float _RangDesCouleurs;
        float4 _Prise[3];        // de la pièce au corps au repos, trois lignes
        int _Os;

        struct Entree
        {
            float3 position : POSITION;
            half4 normale : NORMAL;
            half4 teinte : COLOR;
            float2 uv : TEXCOORD0;
            half4 etat : TEXCOORD1;
            uint rang : SV_InstanceID;
        };
        struct Passage
        {
            float4 clip : SV_POSITION;
            float3 monde : TEXCOORD0;
            half3 normale : TEXCOORD1;
            half4 teinte : TEXCOORD2;
            float2 uv : TEXCOORD3; // en mètres
            nointerpolation half4 etat : TEXCOORD4;
            nointerpolation uint rang : TEXCOORD5;
        };

        void Placer(Entree e, uint rang, out float3 p, out float3 n)
        {
            Passant q = _Passants[rang]; float3x4 m = LireUnOs((uint)_Os, q.geste.xyz); if (q.avant.w < 0.999) m = LireUnOs((uint)_Os, q.avant.xyz) * (1 - q.avant.w) + m * q.avant.w;
            float4 o = float4(e.position, 1); p = float3(dot(_Prise[0], o), dot(_Prise[1], o), dot(_Prise[2], o)); n = float3(dot(_Prise[0].xyz, e.normale.xyz), dot(_Prise[1].xyz, e.normale.xyz), dot(_Prise[2].xyz, e.normale.xyz));
            float3x3 r = Tourner(q.place.w); p = mul(r, mul(m, float4(p, 1)) * q.geste.w) + q.place.xyz; n = normalize(mul(r, mul((float3x3)m, n)));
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
                Passage o = (Passage)0; float3 n; o.rang = e.rang + (uint)_Premier; Placer(e, o.rang, o.monde, n);
                o.clip = TransformWorldToHClip(o.monde); o.normale = n; o.teinte = half4(SRGBToLinear(e.teinte.rgb), e.teinte.a); o.uv = e.uv; o.etat = e.etat; return o;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                Fondre(i.rang, i.clip); uint c = (uint)(i.etat.x * 255 + 0.5); float4 r = _BatiCouches[c]; float2 uv = i.uv * r.x; half hasard = _Passants[i.rang].teintes[2].w;
                half4 image = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, uv, c), relief = SAMPLE_TEXTURE2D_ARRAY(_Relief, sampler_Relief, uv, c); half3 nGrand = normalize(i.normale);

                Matiere m = (Matiere)0; m.plancher = c == (uint)_RangDesCouleurs ? 0.62 : 0.2; m.couleur = image.rgb * r.y * i.teinte.rgb * lerp(0.8, 1.2, frac(i.etat.y + hasard * 5.3));
                if (c == (uint)_RangDesCouleurs) m.couleur = lerp(m.couleur, dot(m.couleur, half3(0.2126, 0.7152, 0.0722)), 0.34); // une teinture de 1400 a passé au soleil et à l'eau
                m.normale = NormaleDeTexture(relief.xy, nGrand, i.monde, uv, 1.0); m.rugosite = 0.4 + 0.6 * relief.z; m.occlusion = relief.w * (0.3 + 0.7 * i.teinte.a);
                // Les mains l'ont usé, la boue le tache ; son bruit suit l'objet, pas le lieu où il passe.
                half4 grain = Bruit(i.uv + hasard * 9, 1.3); m.couleur *= lerp(0.80, 1.12, grain.r); m.couleur = lerp(m.couleur, m.couleur * 1.35 + 0.008, i.etat.z * smoothstep(0.35, 0.75, grain.g) * 0.7);

                half exposition = Exposition(i.monde, grain.r), neige = CouvertureDeNeige(i.monde, nGrand.y, m.normale.y, 1 - image.a, r.z * 0.6, exposition) * 0.3;
                Enneiger(m, i.monde, nGrand, neige, exposition, relief.w);
                return half4(Eclairer(m, i.monde, i.clip, Ouverture(i.monde, nGrand)), 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ZWrite On ZTest LEqual ColorMask 0 Cull Off
            HLSLPROGRAM
            #pragma vertex SommetOmbre
            #pragma fragment Rien
            float3 _LightDirection;
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"
            Passage SommetOmbre(Entree e)
            {
                Passage o = (Passage)0; float3 n; Placer(e, e.rang + (uint)_Premier, o.monde, n);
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
            Passage SommetProfond(Entree e) { Passage o = (Passage)0; float3 n; o.rang = e.rang + (uint)_Premier; Placer(e, o.rang, o.monde, n); o.clip = TransformWorldToHClip(o.monde); return o; }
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
            Passage SommetNormal(Entree e) { Passage o = (Passage)0; float3 n; o.rang = e.rang + (uint)_Premier; Placer(e, o.rang, o.monde, n); o.normale = n; o.clip = TransformWorldToHClip(o.monde); return o; }
            half4 Normale(Passage i) : SV_Target { Fondre(i.rang, i.clip); return half4(normalize(i.normale), 0); }
            ENDHLSL
        }
    }
}
