// Un incendie : de grandes langues de feu qui naissent, montent et se défont, la lueur autour d'elles, et les étincelles que le vent
// emporte. Comme la fumée, rien n'est stocké : tout vient de l'heure et du hasard du foyer. `_PartQuiFume` dit sa force, de 0 à 1.
Shader "Forge/Montagne/Brasier"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent+2" }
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
            #define LANGUES 5
            #define LUEUR 5    // le rang de la lueur ; les étincelles viennent après elle

            // Chaque foyer a ses `_Bouffees` carrés : ses langues, sa lueur, ses étincelles. `vie` : la sorte, la force, le hasard, l'âge.
            Passage Sommet(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                Passage o = (Passage)0; uint n = (uint)_Bouffees; float4 f = _Foyers[rang / n]; uint k = rang % n; float t = _MontVent.w;
                float cours = t * (k < LANGUES ? 0.62 : 0.34) + f.w * 13 + k * 0.618, tour = floor(cours), age = frac(cours);
                float h = frac(sin(dot(float3(tour, k, f.w * 91), float3(12.99, 78.23, 37.71))) * 43758.5), h2 = frac(h * 57.31), h3 = frac(h * 131.7);
                float3 p = float3(f.x, lerp(f.y, _Chute.x, _Chute.y), f.z); float2 vent = _MontVent.xy * _MontVent.z;
                if (k < LANGUES)
                {
                    float grand = _PartQuiFume * lerp(1.5, 3.5, h) * lerp(0.75, 1.1, frac(f.w * 5.3)), monte = smoothstep(0, 0.3, age) * (1 - smoothstep(0.6, 1, age));
                    p += float3((h2 - 0.5) * 1.7, grand * (0.36 + 0.5 * age), (h3 - 0.5) * 1.7); p.xz += vent * (0.3 + 1.1 * age);
                    o.vie = float4(0, monte * saturate(_PartQuiFume * 1.6), h, t); Tendre(o, p, COINS[sommet], float2(grand * lerp(0.34, 0.52, h2), grand * 0.62), (h3 - 0.5) * 0.4 - vent.x * 0.12);
                }
                else if (k == LUEUR) { o.vie = float4(1, _PartQuiFume * (0.85 + 0.15 * sin(t * 9 + f.w * 50)), 0, 0); Tendre(o, p + float3(0, 1.1, 0), COINS[sommet], 6.5, 0); }
                else
                {
                    float tremble = t * 2.3 + h * 40; p += float3((h2 - 0.5) * 2 + sin(tremble) * 0.5 * age, 0.5 + 11 * age * lerp(0.6, 1.2, h3), (h3 - 0.5) * 2 + cos(tremble * 0.8) * 0.5 * age); p.xz += vent * (1.5 * age + 9 * age * age);
                    o.vie = float4(2, _PartQuiFume * (1 - age) * step(0.25, h2), h, 0); Tendre(o, p, COINS[sommet], lerp(0.022, 0.05, h), 0);
                }
                return o;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                if (i.vie.y < 0.003) discard;
                half passe = Embrumer(_WorldSpaceCameraPos, i.monde - _WorldSpaceCameraPos, false).a, r = saturate(1 - length(i.coin));
                if (i.vie.x > 1.5) return half4(half3(9.0, 3.0, 0.55) * saturate(r * 2.5) * i.vie.y * passe, 0);
                if (i.vie.x > 0.5) return half4(half3(1.0, 0.36, 0.08) * r * r * 0.11 * i.vie.y * Fondu(i, 2.5) * passe, 0);
                float2 q = float2(i.coin.x, i.coin.y * 0.5 + 0.5); // 0 au pied, 1 à la pointe
                half4 a = Bruit(float2(q.x * 0.55 + i.vie.z * 9, q.y * 0.62 - i.vie.w * 0.85), 2.3), b = Bruit(float2(q.x * 0.9 + i.vie.z * 5, q.y * 0.9 - i.vie.w * 1.7), 1.0), d = Bruit(float2(q.x - i.vie.z * 3, q.y - i.vie.w * 2.6), 0.47);
                q.x += (a.g - 0.5) * 1.7 * q.y + (b.g - 0.5) * 0.75 * q.y;
                half large = (0.5 + 0.32 * smoothstep(0, 0.24, q.y)) * pow(saturate(1 - q.y), 0.62), creux = (b.r - 0.42) * 0.8 * q.y + (d.g - 0.5) * 0.34;
                // Son pied se perd dans ce qu'elle brûle.
                half corps = saturate((large - abs(q.x) - creux) * 2.7) * smoothstep(0.02, 0.34, q.y + (d.b - 0.5) * 0.3) * i.vie.y, chaud = saturate(corps * 1.25 - q.y * 0.55 + (a.b - 0.5) * 0.35);
                half3 c = lerp(half3(1.25, 0.16, 0.012), half3(4.2, 1.15, 0.12), smoothstep(0.08, 0.45, chaud)); c = lerp(c, half3(8.5, 4.6, 1.35), smoothstep(0.42, 0.95, chaud));
                half fond = Fondu(i, 0.8) * passe; return half4(c * corps * fond, corps * 0.55 * fond);
            }
            ENDHLSL
        }
    }
}
