// La fumée d'une cheminée, que le vent couche, et celle d'un incendie, plus haute, plus grosse et noire (`_Panache`). Rien n'est stocké :
// l'âge d'une bouffée vient de l'heure, sa place de son âge.
Shader "Forge/Montagne/Fumée"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent" }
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
            #define DUREE 12.0

            Passage Sommet(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                Passage o = (Passage)0; uint n = (uint)_Bouffees; float4 f = _Foyers[rang / n]; uint k = rang % n;
                if (frac(f.w * 7.13) > _PartQuiFume) { o.clip = float4(2, 2, 2, 1); return o; }
                float t = _MontVent.w / DUREE + f.w * 17 + k / _Bouffees, tour = floor(t), age = frac(t);
                float h = frac(sin(dot(float3(tour, k, f.w * 91), float3(12.99, 78.23, 37.71))) * 43758.5), h2 = frac(h * 57.31);
                // Elle monte, chaude, puis se couche dans le vent et s'étale.
                float souffle = _MontVent.z * (0.75 + 0.35 * sin(_MontVent.w * 0.37 + f.w * 40)), monte = (5.6 + _Panache.x) * (1 - exp(-age * 2.3)) * lerp(1.15, 0.75, saturate(souffle));
                f.y = lerp(f.y, _Chute.x, _Chute.y); float3 p = f.xyz + float3(0, monte + (h2 - 0.5) * age * (1.2 + _Panache.y * 2), 0);
                p.xz += _MontVent.xy * souffle * (1.2 * age + 13 * age * age) * (1 + _Panache.w) + (float2(h, h2) - 0.5) * (0.12 + _Panache.y * 0.4 + (1.6 + _Panache.y * 1.5) * age);
                float taille = lerp(0.27 + _Panache.y * 0.6, 2.5 + _Panache.y * 2.1, pow(age, 0.8)) * lerp(0.85, 1.25, h);
                o.vie = float4(age, smoothstep(0, 0.02, age) * pow(1 - age, 1.5) * lerp(2.4, 1, saturate(age * 4.5)) * lerp(0.6, 1, frac(f.w * 3.7)), h, taille);
                Tendre(o, p, COINS[sommet], taille, (h - 0.5) * 6 + age * (h2 - 0.5) * 2.4);
                return o;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                half r2 = dot(i.coin, i.coin); clip(1 - r2);
                half4 a = Bruit(i.coin * 1.1 + i.vie.z * 31 + float2(0, -i.vie.x * 1.2), 5.1), b = Bruit(i.coin * 1.3 + i.vie.z * 17, 2.7);
                half forme = saturate((1 - r2) * 1.25 - 0.28 + (a.r - 0.5) * 1.1 + (b.g - 0.5) * 0.55);
                half alpha = saturate(forme * forme * i.vie.y * lerp(0.54, 0.9, _Panache.z) * (1 + _Epais) * Fondu(i, 0.35 * i.vie.w)) * (1 - _MontMaquette * step(_Panache.x, 0)); // une maquette n'a pas de cheminée qui fume ; un feu s'y voit
                clip(alpha - 0.003);
                // Un volume : le côté du soleil est clair, l'autre bleuit.
                half3 vers = normalize(_WorldSpaceCameraPos - i.monde), droite = normalize(cross(half3(0, 1, 0), vers)), haut = cross(vers, droite);
                half3 n = normalize(droite * i.coin.x + haut * i.coin.y + vers * (0.55 + a.g));
                Light s = GetMainLight();
                half3 lumiere = s.color * (saturate(dot(n, s.direction) * 0.5 + 0.5) * 0.62 + 0.25 * pow(saturate(dot(-vers, s.direction)), 6)) + SampleSH(n);
                half3 c = lerp(half3(0.19, 0.19, 0.20), half3(0.46, 0.465, 0.485), saturate(i.vie.x * 1.6));
                c = lerp(c, lerp(half3(0.012, 0.011, 0.010), half3(0.085, 0.08, 0.078), saturate(i.vie.x * 1.3)), _Panache.z) * lumiere;
                c += _Panache.z * _Panache.z * _Panache.z * half3(1.1, 0.27, 0.04) * exp(-i.vie.x * 30) * saturate(0.75 - i.coin.y) * (0.3 + a.g); // les flammes l'éclairent par-dessous
                half4 brume = Embrumer(_WorldSpaceCameraPos, i.monde - _WorldSpaceCameraPos, false);
                return half4((c * brume.a + brume.rgb) * alpha, alpha);
            }
            ENDHLSL
        }
    }
}
