// L'herbe autour de la caméra : des touffes de quelques brins, plantées par le calcul sur une grille du monde. Une touffe ne
// pousse pas où l'on marche, sur le pavé, dans un labour, sous un toit ni sur la roche ; l'hiver, elle perce la neige par
// plaques. `Herbe.cs` choisit les carreaux ; tout le reste se décide ici, le même brin toujours au même endroit.
Shader "Forge/Montagne/Herbe"
{
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry+10" }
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

            float4 _Carreau;   // coin x, coin z, pas de la grille, touffes par côté
            float4 _Anneau;    // où les touffes naissent, où elles sont entières, où elles déclinent, où elles finissent

            struct Entree
            {
                float3 position : POSITION;  // un brin de sa touffe, haut de 1
                float2 uv : TEXCOORD0;       // hauteur le long du brin ; hasard du brin
                uint rang : SV_InstanceID;
            };
            struct Passage
            {
                float4 clip : SV_POSITION;
                float3 monde : TEXCOORD0;
                half3 normale : TEXCOORD1;
                half4 couleur : TEXCOORD2;   // la couleur ; ce que la touffe cache de lumière
            };

            float4 Hacher(float2 p) { float4 q = frac(p.xyxy * float4(0.1031, 0.1030, 0.0973, 0.1099)); q += dot(q, q.wzxy + 33.33); return frac((q.xxyz + q.yzzw) * q.zywx); }

            Passage Pousser(Entree e)
            {
                Passage o = (Passage)0; o.clip = float4(2, 2, 2, 1);
                uint cote = (uint)_Carreau.w;
                float2 case_ = floor(_Carreau.xy / _Carreau.z + 0.5) + float2(e.rang % cote, e.rang / cote);
                float4 h = Hacher(case_);
                float2 xz = (case_ + h.xy) * _Carreau.z;
                float y = HauteurDuSol(xz), loin = distance(float3(xz.x, y, xz.y), _WorldSpaceCameraPos);
                float taille = smoothstep(_Anneau.x, _Anneau.y, loin) * smoothstep(_Anneau.w, _Anneau.z, loin);
                if (taille < 0.05) return o;
                half4 m = SAMPLE_TEXTURE2D_LOD(_SolMasques, sampler_LinearClamp, CoordonneeDuSol(xz), 0); m.r = PassageNet(m, 0);
                half4 large = BruitNiveau(xz, 17, 1), moyen = BruitNiveau(xz, 4.3, 1);
                // L'herbe s'arrête avant le chemin, s'épaissit par plaques.
                half pousse = saturate(1.25 - m.r * 5.5 - m.g * 1.5 - m.a * 3) * smoothstep(0.1, 0.45, large.g * 0.6 + moyen.r * 0.4 + 0.1) * (1 - 0.8 * saturate((m.b - 1) * 40)) * saturate(1 - Pietine(xz).x * 2.6); // un champ se sarcle, une armée foule
                // La faux laisse des tiges droites, courtes, en rangs, jusqu'à la charrue.
                half4 k = SAMPLE_TEXTURE2D_LOD(_SolCultures, sampler_LinearClamp, CoordonneeDuSol(xz), 0); half laniere = Laniere(m);
                bool tige = Cultive(m, k) * max(k.r, 1 - Avance(_MontChamps.w, frac(laniere * 7.3), xz)) * Avance(_MontChamps.z, laniere, xz) > 0.35;
                if (tige) pousse = 1;
                if (pousse < h.z * 0.8 + 0.06) return o;
                float g = _SolCadre.w / _SolGrille.x;
                float2 pente = float2(HauteurDuSol(xz + float2(g, 0)) - y, HauteurDuSol(xz + float2(0, g)) - y) / g;
                half3 sol = normalize(half3(-pente.x, 1, -pente.y));
                if (sol.y < 0.8 || Exposition(float3(xz.x, y + 0.1, xz.y), 0.5) < 0.6) return o;
                taille *= lerp(0.55, 1.2, h.w) * lerp(0.75, 1.25, moyen.g);
                // Sous la neige il ne reste que les touffes hautes, par plaques.
                half neige = smoothstep(0, 0.6, _MontNeige.x);
                if (neige > 0.01)
                {
                    half plaque = smoothstep(0.54, 0.64, large.r * 0.65 + moyen.r * 0.35);
                    taille *= lerp(1, plaque * 1.5, neige);
                    if (taille < 0.5 * neige) return o;
                }
                float s, c; sincos(h.x * 97, s, c);
                float3 p = e.position; p.xz = float2(p.x * c - p.z * s, p.x * s + p.z * c);
                float haut = 0.2 * taille, large2 = 0.2 * lerp(1, 1.8, saturate(_Carreau.z * 1.4 - 0.3));
                // Le vent couche les brins par vagues.
                float vague = sin(_MontVent.w * 1.7 + dot(xz, float2(0.31, 0.23)) + h.y * 2) * 0.5 + 0.5;
                if (tige) { haut = lerp(0.07, 0.13, h.w); large2 *= 0.62; }
                p.xz = p.xz * large2 + _MontVent.xy * (tige ? 0 : e.uv.x * e.uv.x * _MontVent.z * (0.02 + 0.05 * vague));
                o.monde = float3(xz.x + p.x, y + p.y * haut - 0.015 - dot(p.xz, float2(0, 0)), xz.y + p.z);
                o.monde.y += dot(pente, p.xz);
                o.clip = TransformWorldToHClip(o.monde);
                o.normale = normalize(sol + half3(e.position.x, 0, e.position.z) * 0.35);
                // Verte, jaune ou grise selon la saison, la place et le brin.
                half vert = saturate(VerdeurIci(large, moyen) + (h.w - 0.5) * 0.35 + (e.uv.y - 0.5) * 0.5);
                // Plus fin qu'un point de l'écran, un brin n'a plus ni pied sombre ni pointe claire : il ne garde que la teinte du pré.
                half fondu = smoothstep(16, 58, loin);
                half3 couleur = TeinteDeLHerbe(vert, lerp(saturate(0.12 + e.uv.x * 0.8 + (e.uv.y - 0.5) * 0.3), 0.66, fondu)) * lerp(lerp(0.75, 1.2, e.uv.x), 1.1, fondu);
                if (tige) couleur = VieillirLaPaille(lerp(half3(0.24, 0.165, 0.07), half3(0.60, 0.45, 0.21), e.uv.x) * lerp(0.8, 1.15, h.y));
                // En mai, un brin sur huit porte une fleur, par taches : pissenlit ici, marguerite là.
                half fleurit = _MontTerres.x * step(0.875, h.z * 1.0001) * smoothstep(0.38, 0.6, large.b * 0.6 + moyen.b * 0.4); couleur = lerp(couleur, moyen.r > 0.5 ? half3(0.85, 0.58, 0.03) : half3(0.82, 0.81, 0.74), fleurit * smoothstep(0.62, 0.8, e.uv.x));
                couleur = lerp(couleur, half3(0.75, 0.78, 0.83), neige * saturate(e.uv.x * 1.6 - 0.75) * 0.55 * _MontNeige.w);
                o.couleur = half4(couleur, lerp(lerp(0.6, 1, e.uv.x), 1, fondu));
                return o;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                half3 n = normalize(i.normale), v = GetWorldSpaceNormalizeViewDir(i.monde), l = _MainLightPosition.xyz;
                half ombre = MainLightRealtimeShadow(TransformWorldToShadowCoord(i.monde));
                half ouverture = Ouverture(i.monde, half3(0, 1, 0));
                half face = saturate(dot(n, l) * 0.85 + 0.15), travers = pow(saturate(dot(-v, l) * 0.5 + 0.5), 4) * 0.7;
                half3 c = Palir(i.couleur.rgb) * (_MainLightColor.rgb * ombre * (face + travers) + SampleSH(n) * lerp(0.42, 1, ouverture)) * i.couleur.a;
                return half4(c, 1);
            }
            ENDHLSL
        }
    }
}
