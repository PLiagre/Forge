// Les carreaux et les flèches : leur place sur leur courbe vient de l'heure de la bataille ; arrivés, ils restent fichés en terre. En vol,
// un trait s'étire de ce qu'il parcourt en une image, et n'est jamais plus mince qu'un point de l'écran : on suit la volée de l'œil.
Shader "Forge/Bataille/Traits"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Blend SrcAlpha OneMinusSrcAlpha, Zero One
            ZWrite Off Cull Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Sommet
            #pragma fragment Pixel
            #include "../../Montagne/Shaders/Montagne.hlsl"
            #include "../../Montagne/Shaders/Brume.hlsl"
            struct Trait { float4 depart, vitesse, sorte; };
            StructuredBuffer<Trait> _Traits; float _InstantDesTraits;
            struct Passage { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; float2 uv : TEXCOORD1; nointerpolation float3 vu : TEXCOORD2; }; // le long du trait et en travers ; ce qu'on en voit, son hasard, ce que la terre lui laisse de clarté
            static const float2 COINS[6] = { float2(0, -1), float2(1, 1), float2(1, -1), float2(0, -1), float2(0, 1), float2(1, 1) };

            Passage Sommet(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                Passage o = (Passage)0; Trait q = _Traits[rang]; float t = _InstantDesTraits - q.depart.w, vol = q.vitesse.w; bool fiche = t >= vol; o.clip = float4(2, 2, 2, 1);
                if (t < 0 || (fiche && q.sorte.y > 0.5)) return o; t = min(t, vol); float3 v = q.vitesse.xyz - float3(0, 9.81 * t, 0), sens = normalize(v), pointe = q.depart.xyz + q.vitesse.xyz * t - float3(0, 4.905 * t * t, 0);
                float loin = length(pointe - _WorldSpaceCameraPos); if (fiche && loin > 75) return o;
                // Une rangée le long du bois, puis deux pour l'empennage, croisées.
                uint piece = sommet / 6; float2 c = COINS[sommet % 6]; float long_ = q.sorte.x; if (fiche) pointe += sens * long_ * (0.18 + 0.2 * q.sorte.z); else long_ = max(long_, length(v) * 0.022 * saturate(loin / 60));
                float3 vers = normalize(_WorldSpaceCameraPos - pointe), travers = normalize(cross(sens, vers)); float point_ = loin * 2 / (_ScreenParams.y * UNITY_MATRIX_P._m11), vrai = piece == 0 ? 0.0065 : 0.014, demi = max(vrai, point_ * 0.62); if (piece == 0 && UNITY_MATRIX_P._m11 < 0) demi = abs(demi);
                if (piece > 0) { float3 autre = normalize(cross(travers, sens)); travers = piece == 1 ? normalize(travers + autre) : normalize(travers - autre); if (loin > 60) return o; }
                float part = piece == 0 ? c.x : lerp(0.72, 0.97, c.x); o.monde = pointe - sens * long_ * part + travers * c.y * demi; o.uv = float2(part, piece); o.vu = float3(saturate(vrai / demi) * (fiche ? 0.8 * smoothstep(75, 25, loin) : 1), q.sorte.z, fiche ? lerp(0.42, 0.78, frac(q.sorte.z * 5.1)) : 1); if (!fiche) o.vu.x = max(o.vu.x, 0.34); o.clip = TransformWorldToHClip(o.monde); return o;
            }
            half4 Pixel(Passage i) : SV_Target
            {
                half3 bois = i.uv.y > 0.5 ? lerp(lerp(half3(0.13, 0.115, 0.10), half3(0.27, 0.245, 0.21), frac(i.vu.y * 7.3)), half3(0.20, 0.075, 0.055), step(0.82, i.vu.y)) : i.uv.x < 0.09 ? half3(0.20, 0.20, 0.21) : lerp(half3(0.27, 0.19, 0.11), half3(0.36, 0.28, 0.18), i.vu.y);
                Light s = GetMainLight(TransformWorldToShadowCoord(i.monde)); half3 c = bois * i.vu.z * (s.color * (0.35 + 0.3 * s.shadowAttenuation) + SampleSH(half3(0, 1, 0))); half4 b = Embrumer(_WorldSpaceCameraPos, i.monde - _WorldSpaceCameraPos, false);
                return half4(c * b.a + b.rgb, i.vu.x);
            }
            ENDHLSL
        }
    }
}
