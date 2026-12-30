// La poussière et la neige que lèvent les hommes et les chevaux : des bouffées basses qui s'étalent, que le vent emporte et que le soleil traverse.
Shader "Forge/Bataille/Poussière"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent+10" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Blend One OneMinusSrcAlpha, Zero One
            ZWrite Off Cull Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Sommet
            #pragma fragment Pixel
            #include "../../Montagne/Shaders/Fumee.hlsl"
            struct Bouffee { float4 ou, elan, sorte; };
            StructuredBuffer<Bouffee> _BouffeesLevees; float _InstantDesBouffees;
            struct Grain { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; float2 coin : TEXCOORD1; nointerpolation float4 vie : TEXCOORD2; nointerpolation float blanche : TEXCOORD3; };

            Grain Sommet(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                Grain g = (Grain)0; g.clip = float4(2, 2, 2, 1); Bouffee b = _BouffeesLevees[rang]; float t = _InstantDesBouffees - b.ou.w, age = t / b.sorte.x; if (age < 0 || age >= 1) return g;
                float frein = (1 - exp(-t * 0.9)) / 0.9; float3 p = b.ou.xyz + b.elan.xyz * frein + float3(_MontVent.x, 0, _MontVent.y) * (_MontVent.z * 1.1 + 0.15) * t; float taille = b.elan.w * lerp(0.55, 3.1, pow(age, 0.6)); p.y += taille * 0.28;
                Passage o = (Passage)0; Tendre(o, p, COINS[sommet], float2(taille, taille * 0.72), (b.sorte.w - 0.5) * 1.4); g.clip = o.clip; g.monde = o.monde; g.coin = o.coin; g.vie = float4(age, b.sorte.y * smoothstep(0, 0.07, age) * pow(1 - age, 1.4), b.sorte.w, taille); g.blanche = b.sorte.z; return g;
            }
            half4 Pixel(Grain i) : SV_Target
            {
                half r2 = dot(i.coin, i.coin); clip(1 - r2); half4 a = Bruit(i.coin * 1.2 + i.vie.z * 31 + i.vie.x, 4.7), b = Bruit(i.coin * 1.3 + i.vie.z * 17, 2.3); half forme = saturate((1 - r2) * 1.2 - 0.26 + (a.r - 0.5) * 1.1 + (b.g - 0.5) * 0.5);
                Passage o = (Passage)0; o.clip = i.clip; half alpha = saturate(forme * i.vie.y * Fondu(o, 0.5 * i.vie.w)) * saturate(length(_WorldSpaceCameraPos - i.monde) / 6 - 0.3); clip(alpha - 0.003);
                half3 vers = normalize(_WorldSpaceCameraPos - i.monde), droite = normalize(cross(half3(0, 1, 0), vers)), haut = cross(vers, droite), n = normalize(droite * i.coin.x + haut * i.coin.y + vers * (0.55 + a.g)); Light s = GetMainLight();
                half3 lumiere = s.color * (saturate(dot(n, s.direction) * 0.5 + 0.5) * 0.6 + 0.35 * pow(saturate(dot(-vers, s.direction)), 5)) + SampleSH(n), c = lerp(half3(0.30, 0.235, 0.155), half3(0.76, 0.79, 0.84), i.blanche) * lerp(0.85, 1.1, b.b) * lumiere;
                half4 brume = Embrumer(_WorldSpaceCameraPos, i.monde - _WorldSpaceCameraPos, false); return half4((c * brume.a + brume.rgb) * alpha, alpha);
            }
            ENDHLSL
        }
    }
}
