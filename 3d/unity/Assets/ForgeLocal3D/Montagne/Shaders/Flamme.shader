// La flamme d'une torche, et la lueur autour d'elle.
Shader "Forge/Montagne/Flamme"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent+1" }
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
            #include "Fumee.hlsl"

            // Deux carrés par torche : la flamme, puis la lueur autour d'elle.
            Passage Sommet(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                Passage o = (Passage)0; float4 f = _Foyers[rang / 2]; bool halo = rang % 2 == 1; float t = _MontVent.w;
                float vacille = 0.85 + 0.15 * sin(t * 11 + f.w * 50) * sin(t * 7.3 + f.w * 23);
                o.vie = float4(halo ? 1 : 0, vacille * _PartQuiFume, f.w, t);
                float3 p = f.xyz + float3(0, halo ? 0.05 : 0.2, 0); if (!halo) p.xz += _MontVent.xy * _MontVent.z * 0.05;
                Tendre(o, p, COINS[sommet], halo ? float2(1.7, 1.7) : float2(0.17, 0.33), 0);
                return o;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                half passe = Embrumer(_WorldSpaceCameraPos, i.monde - _WorldSpaceCameraPos, false).a;
                if (i.vie.x > 0.5) { half r = saturate(1 - length(i.coin)); return half4(half3(1.0, 0.42, 0.12) * r * r * r * 0.22 * i.vie.y * Fondu(i, 0.5) * passe, 0); }
                float2 q = float2(i.coin.x, i.coin.y * 0.5 + 0.5); // 0 au pied, 1 à la pointe
                half4 a = Bruit(float2(q.x * 0.6 + i.vie.z * 9, q.y * 0.8 - i.vie.w * 1.9), 1.9), b = Bruit(float2(q.x + i.vie.z * 5, q.y - i.vie.w * 3.1), 0.9);
                q.x += (a.g - 0.5) * 1.5 * q.y + (b.g - 0.5) * 0.5 * q.y;
                half large = sqrt(saturate(q.y * 5)) * pow(saturate(1 - q.y), 0.75) * 0.78, corps = saturate((large - abs(q.x)) * 4.5);
                half coeur = saturate((large * 0.6 - abs(q.x)) * 4) * saturate(1.15 - q.y * 1.3);
                return half4(lerp(half3(2.6, 0.55, 0.06), half3(5.2, 2.9, 0.75), coeur) * corps * i.vie.y * passe, corps * 0.35);
            }
            ENDHLSL
        }
    }
}
