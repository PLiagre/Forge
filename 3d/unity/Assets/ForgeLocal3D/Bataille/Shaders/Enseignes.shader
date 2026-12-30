// Les enseignes des troupes : une hampe, un fer, une étoffe que le vent fait battre et que la course couche. Vues de loin, elles
// grandissent un peu : c'est à elles qu'on reconnaît une troupe.
Shader "Forge/Bataille/Enseignes"
{
    Properties { [NoScaleOffset] _Armes("Armes des pays", 2DArray) = "" {} }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }
        Cull Off
        HLSLINCLUDE
        #pragma target 4.5
        #include "../../Montagne/Shaders/Montagne.hlsl"
        struct Enseigne { float4 place, allure, sorte; };
        StructuredBuffer<Enseigne> _Enseignes; float _PointDEcran; // ce que couvre un point de l'écran, à un mètre de l'œil : le même quand c'est l'ombre qui se dessine
        TEXTURE2D_ARRAY(_Armes); SAMPLER(sampler_Armes);
        struct Entree { float3 position : POSITION; float3 normale : NORMAL; float3 uv : TEXCOORD0; uint rang : SV_InstanceID; };
        struct Passage { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; half3 normale : TEXCOORD1; float3 uv : TEXCOORD2; nointerpolation float4 sorte : TEXCOORD3; };

        #define LARGE 1.18
        #define HAUTE 1.36
        #define SOMMET 3.82

        // Un point de l'étoffe autour de sa hampe droite : `u` vers le battant, `v` vers le haut. L'étoffe file dans le vent, retombe quand il manque, et bat.
        float3 Etoffe(float u, float v, float2 vent, float souffle, float hasard, float pointue)
        {
            float t = _MontVent.w, long_ = LARGE * (1 + 0.35 * pointue), haut = HAUTE * lerp(1, 0.62, pointue) * (1 - pointue * 0.62 * u), pend = lerp(0.95, 0.06, souffle) * u;
            float vague = sin(u * 6.6 - t * (4.5 + 4 * souffle) + hasard * 40 + v * 1.1) * 0.13 + sin(u * 11.5 - t * (7.4 + 5 * souffle) + hasard * 17 - v * 2.3) * 0.045;
            float2 travers = float2(-vent.y, vent.x); float recule = sqrt(max(0.05, 1 - pend * pend * 0.55));
            float3 p; p.xz = vent * (u * long_ * recule * (1 - 0.06 * abs(vague) * 6)) + travers * (vague * smoothstep(0, 0.35, u) * (0.6 + 0.8 * souffle)); p.y = SOMMET - (1 - v) * haut - HAUTE * 0.5 * pointue * u * 0.3 - pend * long_ * 0.62 + vague * 0.18 * u;
            return p;
        }

        Passage Poser(Entree e)
        {
            Passage o = (Passage)0; Enseigne q = _Enseignes[e.rang]; o.uv = e.uv; o.sorte = q.sorte; float s, c; sincos(q.place.w, s, c); float2 devant = float2(s, c), droite = float2(c, -s);
            // Le vent du jour, moins la course de qui la porte.
            float2 air = _MontVent.xy * (0.8 + 2.4 * _MontVent.z) - devant * q.allure.w * 0.55; float fort = length(air); air = fort > 0.01 ? air / fort : -devant; float souffle = saturate(0.42 + 0.4 * fort + 0.1 * sin(_MontVent.w * 0.9 + q.sorte.z * 30)) * (1 - q.allure.z);
            float3 p, n;
            if (e.uv.z == 1)
            {
                const float D = 0.03; p = Etoffe(e.uv.x, e.uv.y, air, souffle, q.sorte.z, q.sorte.y); n = normalize(cross(Etoffe(e.uv.x, e.uv.y + D, air, souffle, q.sorte.z, q.sorte.y) - p, Etoffe(e.uv.x + D, e.uv.y, air, souffle, q.sorte.z, q.sorte.y) - p) + 1e-5);
            }
            else { p = e.position; n = e.normale; }
            // De loin, elle grandit pour qu'on la lise.
            float loin = length(_WorldSpaceCameraPos - q.place.xyz), grand = lerp(1, clamp(loin / 110, 1, 1.9), 1 - q.allure.z); p *= grand; if (e.uv.z != 1) p.xz *= max(1, loin * _PointDEcran * 0.45 / (0.021 * grand));
            // Elle penche vers l'avant quand on marche ; lâchée, elle se couche de côté.
            float penche = q.allure.x, tombe = q.allure.z * 1.5; float2 sens = devant * cos(q.sorte.z * 6.3) + droite * sin(q.sorte.z * 6.3);
            p.xz += devant * p.y * penche; float y = p.y; p.y = y * cos(tombe); p.xz += sens * y * sin(tombe); if (q.allure.z > 0) p.y = max(p.y, 0.05 + 0.05 * e.uv.x);
            o.monde = p + q.place.xyz; o.normale = n; return o;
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
            Passage Sommet(Entree e) { Passage o = Poser(e); o.clip = TransformWorldToHClip(o.monde); return o; }
            half4 Pixel(Passage i, bool face : SV_IsFrontFace) : SV_Target
            {
                half3 oeil = GetWorldSpaceNormalizeViewDir(i.monde), n = normalize(i.normale); if (dot(n, oeil) < 0) n = -n; Matiere m = (Matiere)0; m.normale = n; m.occlusion = 1; m.plancher = 0.34; half4 grain = Bruit(i.uv.xy * 0.6 + i.sorte.z * 9, 1);
                if (i.uv.z > 1.5) { m.couleur = half3(0.52, 0.50, 0.47); m.metal = 0.9; m.rugosite = 0.42; }
                else if (i.uv.z < 0.5) { m.couleur = lerp(half3(0.16, 0.10, 0.055), half3(0.24, 0.16, 0.09), grain.g); m.rugosite = 0.8; }
                else
                {
                    m.couleur = SAMPLE_TEXTURE2D_ARRAY(_Armes, sampler_Armes, i.uv.xy, i.sorte.x).rgb * lerp(0.86, 1.05, grain.b); m.rugosite = 0.86; m.couleur *= lerp(1, 0.72, smoothstep(0.9, 1, i.uv.x) * grain.r);
                    // Le soleil passe à travers l'étoffe.
                    Light s = GetMainLight(TransformWorldToShadowCoord(i.monde)); m.emission = m.couleur * s.color * s.shadowAttenuation * saturate(-dot(n, s.direction)) * 0.34;
                }
                half exposition = Exposition(i.monde, grain.r); Enneiger(m, i.monde, n, CouvertureDeNeige(i.monde, abs(n.y), abs(n.y), grain.g, 0.25, exposition) * 0.3, exposition, 1); m.emission += half3(1.0, 0.72, 0.28) * i.sorte.w * 0.10;
                return half4(Eclairer(m, i.monde, i.clip, Ouverture(i.monde, half3(0, 1, 0))), 1);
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
            Passage SommetOmbre(Entree e) { Passage o = Poser(e); o.clip = ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(o.monde, o.normale, _LightDirection))); return o; }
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
            Passage SommetProfond(Entree e) { Passage o = Poser(e); o.clip = TransformWorldToHClip(o.monde); return o; }
            half Profondeur(Passage i) : SV_Target { return i.clip.z; }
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
            Passage SommetNormal(Entree e) { Passage o = Poser(e); o.clip = TransformWorldToHClip(o.monde); return o; }
            half4 Normale(Passage i) : SV_Target { half3 n = normalize(i.normale); if (dot(n, GetWorldSpaceNormalizeViewDir(i.monde)) < 0) n = -n; return half4(n, 0); }
            ENDHLSL
        }
    }
}
