// Les montagnes autour du site : bois, prés, barres de roche et neige, choisis d'après l'altitude et la pente du vrai relief.
// Rien n'y est posé : à ces distances, tout se lit dans la couleur et la lumière d'une surface.
Shader "Forge/Montagne/Lointain"
{
    Properties { [NoScaleOffset] _LoinHauteur("Hauteurs, au seizième de mètre", 2D) = "black" {} }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry-10" }

        HLSLINCLUDE
        #pragma target 4.5
        #include "SolDeMontagne.hlsl"
        TEXTURE2D(_LoinHauteur);
        TEXTURE2D(_LoinBois);
        float4 _MontArbres; // feuilles tenues ; leur vert ; givre ; neige sur les branches
        float4 _LoinCadre; // coin x, coin z, un sur la largeur, points de côté
        float _LoinBoisDemi; // jusqu'où, depuis la place, l'image des bois dit où ils sont
        struct Passage { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; };
        Passage Sommet(float3 position : POSITION) { Passage o; o.monde = position; o.clip = TransformWorldToHClip(position); return o; }
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Pixel

            // La hauteur lissée (B-spline cubique, quatre lectures).
            float Hauteur(float2 xz)
            {
                float2 g = (xz - _LoinCadre.xy) * _LoinCadre.z * _LoinCadre.w - 0.5, i = floor(g), f = g - i, f2 = f * f, f3 = f2 * f;
                float2 w0 = (1 - 3 * f + 3 * f2 - f3) / 6, w1 = (4 - 6 * f2 + 3 * f3) / 6, w3 = f3 / 6, w2 = 1 - w0 - w1 - w3;
                float2 s0 = w0 + w1, s1 = w2 + w3, t0 = (i - 0.5 + w1 / s0) / _LoinCadre.w, t1 = (i + 1.5 + w3 / s1) / _LoinCadre.w;
                float a = SAMPLE_TEXTURE2D_LOD(_LoinHauteur, sampler_LinearClamp, float2(t0.x, t0.y), 0).r, b = SAMPLE_TEXTURE2D_LOD(_LoinHauteur, sampler_LinearClamp, float2(t1.x, t0.y), 0).r;
                float c = SAMPLE_TEXTURE2D_LOD(_LoinHauteur, sampler_LinearClamp, float2(t0.x, t1.y), 0).r, d = SAMPLE_TEXTURE2D_LOD(_LoinHauteur, sampler_LinearClamp, float2(t1.x, t1.y), 0).r;
                return ((a * s0.x + b * s1.x) * s0.y + (c * s0.x + d * s1.x) * s1.y) * (65535.0 / 16);
            }

            half4 Pixel(Passage i) : SV_Target
            {
                float3 p = i.monde; float loin = distance(p, _WorldSpaceCameraPos), e = max(16, loin * 0.0016), h = p.y;
                float2 g = float2(Hauteur(p.xz + float2(e, 0)) - Hauteur(p.xz - float2(e, 0)), Hauteur(p.xz + float2(0, e)) - Hauteur(p.xz - float2(0, e))) / (2 * e);
                half pente = length(g);
                half4 vaste = Bruit(p.xz, 3100), large = Bruit(p.zx, 830), moyen = Bruit(p.xz, 233), fin = Bruit(p.zx, 61);
                half detail = saturate(1.4 - loin / 9000);

                // Les barres de calcaire, en bancs presque plats ; dessous, l'éboulis.
                half roche = smoothstep(0.84, 1.22, pente + (large.g - 0.5) * 0.4 + (moyen.g - 0.5) * 0.35);
                half bancs = Bruit(float2(h * 2.1 + moyen.r * 60, p.x * 0.13 + p.z * 0.11), 190).b;
                half3 pierre = lerp(half3(0.10, 0.10, 0.095), half3(0.30, 0.29, 0.265), saturate(bancs * 1.25 - 0.12 + (fin.g - 0.5) * 0.9 * detail + (moyen.b - 0.5) * 0.5)) * lerp(1.05, 0.7, large.b);

                // Le bois monte jusque vers seize cents mètres ; il laisse les fonds plats aux prés, et des clairières.
                half etage = smoothstep(300, 400, h + (large.r - 0.5) * 130) * smoothstep(1660, 1440, h + (large.g - 0.5) * 300 + (moyen.r - 0.5) * 120);
                half bois = etage * smoothstep(0.42, 0.56, pente * 1.15 + (vaste.r - 0.5) * 0.5 + (large.b - 0.5) * 0.65 + (moyen.b - 0.5) * 0.35 + 0.22) * (1 - roche * 0.85);
                float2 uvBois = p.xz / _LoinBoisDemi * 0.5 + 0.5; half connu = saturate((0.5 - max(abs(uvBois.x - 0.5), abs(uvBois.y - 0.5))) * 14);
                bois = lerp(bois, SAMPLE_TEXTURE2D(_LoinBois, sampler_LinearClamp, uvBois).r * (1 - roche * 0.6), connu);
                bois = saturate((bois - 0.5) * 2.2 + 0.5 + (fin.g - 0.5) * 0.7 * detail);
                half feuillu = saturate(1.05 - (h - 330) / 760 + (moyen.r - 0.5) * 1.6 + (large.r - 0.5) * 0.8);
                half cime = lerp(0.5, fin.b * 0.55 + Bruit(p.xz, 27).b * 0.45, detail);
                half3 roux = lerp(half3(0.115, 0.048, 0.02), half3(0.20, 0.115, 0.034), saturate(moyen.g * 1.3 - 0.15)), nu = half3(0.082, 0.068, 0.058);
                half3 couvert = lerp(half3(0.018, 0.029, 0.017), lerp(nu, lerp(roux, half3(0.045, 0.07, 0.018), _MontArbres.y * 0.9), _MontArbres.x), feuillu);
                couvert *= lerp(0.42, 1.5, cime);

                // Les fonds : des prés et des champs, par pièces.
                float2 q = float2(dot(p.xz, float2(0.86, 0.51)), dot(p.xz, float2(-0.51, 0.86))) / float2(170, 74) + (large.rg - 0.5) * 1.4;
                half piece = frac(sin(dot(floor(q), float2(12.9898, 78.233))) * 43758.5453);
                half3 pre = TeinteDeLHerbe(VerdeurIci(large, moyen), 0.62) * lerp(0.95, 1.4, moyen.r);
                half plat = smoothstep(0.24, 0.1, pente) * smoothstep(420, 340, h);
                pre = lerp(pre, piece < 0.3 ? half3(0.105, 0.078, 0.05) : piece < 0.62 ? half3(0.235, 0.185, 0.095) : pre, plat * 0.75);
                half3 couleur = lerp(lerp(pre, pierre, roche), couvert, bois);

                // La neige : dans la vallée comme au site ; au-dessus de dix-huit cents mètres, elle tient dès l'automne.
                half haute = smoothstep(1720, 2080, h + (large.r - 0.5) * 320 + (moyen.g - 0.5) * 160);
                half q0 = max(_MontNeige.x, haute), retenue = smoothstep(1.25, 0.62, pente + (moyen.g - 0.5) * 0.5 + (fin.r - 0.5) * 0.35 * detail + (bancs - 0.5) * 0.9 * roche);
                half neige = saturate(q0 * 1.25 * retenue + (moyen.b - 0.5) * 0.3 * (1 - q0));
                // Dans un bois d'hiver, le sol blanc paraît entre les troncs, et les sapins en portent.
                neige *= lerp(1, lerp(0.16, 0.5, saturate(feuillu * (1 - _MontArbres.x))) * lerp(0.55, 1.35, cime), bois);
                couleur = lerp(couleur, half3(0.69, 0.725, 0.785), saturate(neige));

                half rude = (1 - 0.6 * neige) * detail;
                half3 n = normalize(half3(-g.x + (cime - 0.5) * 0.9 * bois * detail + (fin.r - 0.5) * 0.7 * rude * (1 - bois), 1, -g.y + (Bruit(p.xz, 27).g - 0.5) * 0.9 * bois * detail + (fin.a - 0.5) * 0.7 * rude * (1 - bois)));
                Light soleil = GetMainLight();
                half creux = saturate(1 - 0.35 * roche * (1 - bancs) - 0.3 * bois * (1 - cime));
                return half4(Palir(couleur) * (SampleSH(n) * creux + soleil.color * saturate(dot(n, soleil.direction))), 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On ColorMask R
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Profondeur
            half Profondeur(Passage i) : SV_Target { return i.clip.z; }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            ZWrite On
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Normale
            half4 Normale(Passage i) : SV_Target { return half4(0, 1, 0, 0); }
            ENDHLSL
        }
    }
}
