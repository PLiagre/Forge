// Les hautes herbes des prés qu'on n'a pas fauchés : des touffes de tiges photographiées, sur deux cartes croisées, plantées par
// le calcul comme l'herbe rase (`Herbe.shader`). Elles bordent les chemins et les champs, courent par grandes taches dans les
// prés, et percent encore la neige, sèches, en hiver. Les blés sont de la même venue, serrés, jusqu'à la faux.
Shader "Forge/Montagne/Herbe haute"
{
    Properties { [NoScaleOffset] _Planche("Rameaux, découpe en alpha", 2D) = "white" {} }
    SubShader
    {
        Tags { "RenderType" = "TransparentCutout" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Cull Off
            HLSLPROGRAM
            #pragma vertex Pousser
            #pragma fragment Pixel
            #pragma target 4.5
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include "SolDeMontagne.hlsl"
            #define FORGE_SANS_ARBRES
            #include "Feuillage.hlsl"
            TEXTURE2D(_Planche); SAMPLER(sampler_Planche); float4 _Planche_TexelSize;

            float4 _Carreau;   // coin x, coin z, pas de la grille, touffes par côté
            float4 _Anneau;    // où les touffes naissent, où elles sont entières, où elles déclinent, où elles finissent
            struct Entree { float3 position : POSITION; float2 uv : TEXCOORD0; uint rang : SV_InstanceID; };
            struct Passage { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; half3 normale : TEXCOORD1; half4 couleur : TEXCOORD2; float2 uv : TEXCOORD3; };
            float4 Hacher(float2 p) { float4 q = frac(p.xyxy * float4(0.1031, 0.1030, 0.0973, 0.1099)); q += dot(q, q.wzxy + 33.33); return frac((q.xxyz + q.yzzw) * q.zywx); }

            Passage Pousser(Entree e)
            {
                Passage o = (Passage)0; o.clip = float4(2, 2, 2, 1);
                uint cote = (uint)_Carreau.w;
                float2 case_ = floor(_Carreau.xy / _Carreau.z + 0.5) + float2(e.rang % cote, e.rang / cote);
                float4 h = Hacher(case_ + 41);
                float2 xz = (case_ + h.xy) * _Carreau.z;
                float loin = distance(xz, _WorldSpaceCameraPos.xz), taille = smoothstep(_Anneau.x, _Anneau.y, loin) * smoothstep(_Anneau.w, _Anneau.z, loin);
                if (taille < 0.05) return o;
                float2 uvSol = CoordonneeDuSol(xz);
                if (any(uvSol < 0.002) || any(uvSol > 0.998)) return o;
                half4 m = SAMPLE_TEXTURE2D_LOD(_SolMasques, sampler_LinearClamp, uvSol, 0), k = SAMPLE_TEXTURE2D_LOD(_SolCultures, sampler_LinearClamp, uvSol, 0); m.r = PassageNet(m, 0);
                half4 vaste = lerp(BruitNiveau(xz, 61, 0), BruitNiveau(float2(dot(xz, float2(0.77, 0.64)), dot(xz, float2(-0.64, 0.77))), 97, 0), 0.5), large = BruitNiveau(xz, 17, 0), moyen = BruitNiveau(xz, 4.3, 1);
                // Le bord d'un chemin et d'un champ ne se fauche pas ; un pré, si, sauf par taches.
                half lisiere = smoothstep(0.02, 0.06, m.r) * smoothstep(0.26, 0.12, m.r) + smoothstep(0.03, 0.1, m.a) * smoothstep(0.4, 0.2, m.a);
                half pre = smoothstep(0.49, 0.6, vaste.r * 0.5 + large.g * 0.3 + moyen.r * 0.2);
                half pousse = max(pre * (1 - _MontTerres.y), lisiere * 0.75) * saturate(1.15 - m.r * 6 - m.a * 5 - m.g * 3) * (1 - saturate(k.b * 1.4) * 0.75) * (1 - saturate((k.r + k.g) * 4)) * saturate(1 - Pietine(xz).x * 3);
                half laniere = Laniere(m), ble = Debout(Cultive(m, k), laniere, xz); bool epi = ble > 0.08;
                if (!epi && pousse < h.z * 1.05 + 0.12) return o;
                float y = HauteurDuSol(xz), g = _SolCadre.w / _SolGrille.x;
                float2 pente = float2(HauteurDuSol(xz + float2(g, 0)) - y, HauteurDuSol(xz + float2(0, g)) - y) / g;
                if (dot(pente, pente) > 0.36 || Exposition(float3(xz.x, y + 0.2, xz.y), 0.5) < 0.6) return o;
                half neige = smoothstep(0, 0.6, _MontNeige.x);
                if (h.w < neige * 0.62) return o;
                taille *= epi ? ble * lerp(0.92, 1.12, h.w) * lerp(0.9, 1.08, moyen.g) : lerp(0.55, 1.15, h.w) * lerp(0.8, 1.2, moyen.g) * lerp(1, 0.7, neige) * (1 - 0.45 * _MontTerres.y);
                // Vue de haut, une touffe n'est qu'une croix : elle s'efface dans l'herbe rase. À hauteur d'homme, elle garde sa taille.
                half dessus = normalize(_WorldSpaceCameraPos - float3(xz.x, y, xz.y)).y * smoothstep(3, 9, _WorldSpaceCameraPos.y - y); taille *= epi ? 1 - smoothstep(0.22, 0.5, dessus) : 1 - 0.8 * smoothstep(0.3, 0.75, dessus);
                float s, c; sincos(h.x * 97, s, c); e.position.xz *= lerp(0.5, 1.2, e.position.y); // elle s'ouvre vers le haut
                float3 p = float3(e.position.x * c - e.position.z * s, e.position.y, e.position.x * s + e.position.z * c) * float3(lerp(0.75, 1.25, h.y), lerp(0.7, 1.15, h.x), lerp(0.75, 1.25, h.y)) * taille;
                float vague = sin(_MontVent.w * 1.5 + dot(xz, float2(0.31, 0.23)) + h.y * 2) * 0.5 + 0.5;
                p.xz += _MontVent.xy * (e.position.y * e.position.y * _MontVent.z * (0.05 + 0.16 * vague));
                o.monde = float3(xz.x + p.x, y - 0.04 + p.y + dot(pente, p.xz), xz.y + p.z);
                o.clip = TransformWorldToHClip(o.monde);
                o.normale = normalize(half3(e.position.x * c * 0.5, 1, e.position.x * s * 0.5));
                o.uv = float2((e.uv.x + (h.y > 0.9 ? 3 : 2)) * 0.25, e.uv.y * 0.22);
                half vert = saturate(VerdeurIci(large, moyen) * lerp(0.75, 1.2, saturate(_MontSaison.z * 2.4 - 1.4)) + (h.w - 0.5) * 0.5 - e.position.y * 0.45) * (1 - neige);
                o.couleur = half4((epi ? TeinteDesBles(laniere, saturate(0.2 + e.position.y * 0.8)) : TeinteDeLHerbe(vert, saturate(0.3 + e.position.y * 0.7))) * lerp(0.75, 1.1, h.y), lerp(lerp(0.45, 0.8, smoothstep(12, 60, loin)), 1, e.position.y));
                return o;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                half4 t = SAMPLE_TEXTURE2D(_Planche, sampler_Planche, i.uv);
                float niveau = max(0, 0.5 * log2(max(dot(ddx(i.uv), ddx(i.uv)), dot(ddy(i.uv), ddy(i.uv))) * _Planche_TexelSize.z * _Planche_TexelSize.z));
                clip(t.a * (1 + niveau * 0.22) - Seuil(i.clip, niveau * 0.45, 0.36));
                half3 n = normalize(i.normale), v = GetWorldSpaceNormalizeViewDir(i.monde), l = _MainLightPosition.xyz;
                half ombre = MainLightRealtimeShadow(TransformWorldToShadowCoord(i.monde));
                half face = saturate(dot(n, l) * 0.8 + 0.2), travers = pow(saturate(dot(-v, l) * 0.5 + 0.5), 4) * 0.8;
                half3 c = i.couleur.rgb * lerp(0.7, 1.45, saturate(dot(t.rgb, half3(1.6, 1.9, 0.6))));
                return half4(Palir(c) * (_MainLightColor.rgb * ombre * (face + travers) + SampleSH(n)) * i.couleur.a, 1);
            }
            ENDHLSL
        }
    }
}
