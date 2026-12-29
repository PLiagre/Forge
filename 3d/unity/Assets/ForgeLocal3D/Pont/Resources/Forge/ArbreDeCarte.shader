// Un arbre de la carte (`ArbresDeCarte`) : un carré face à la caméra, qui porte le cliché d'un arbre de Chambéry pris de la hauteur la plus
// proche de celle d'où on le regarde. Sa place se tire de son rang dans la grille, toujours la même pour un même arbre ; le sol dit
// si elle est boisée, et le climat s'il est de sapins, de mélèzes ou de feuillus, et s'il a ses feuilles.
Shader "Forge/ArbreDeCarte"
{
    Properties
    {
        [NoScaleOffset] _Cliches("Clichés, découpe en alpha", 2D) = "black" {}
        [NoScaleOffset] _Normales("Normales, lumière en alpha", 2D) = "bump" {}
    }
    SubShader
    {
        Tags { "RenderType" = "TransparentCutout" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest-60" }
        Cull Off
        HLSLINCLUDE
        #pragma target 4.5
        #include "../../Shaders/Terre.hlsl"
        TEXTURE2D(_Cliches); SAMPLER(sampler_Cliches); TEXTURE2D(_Normales);
        float4 _Arbres;       // l'écart des places au plus près, en km ; le niveau de la grille ; la part du passage au suivant ; la taille d'un arbre
        float4 _ArbresCadre;  // la première place de la grille, à ce niveau ; et le nombre de ses colonnes
        float4 _Planche;      // les colonnes et les rangées de la planche, et le côté d'un cliché en pixels
        float4 _Elevations;   // la hauteur de vue de chaque colonne
        float4 _Formes[32], _Sortes[3];
        struct V { float4 clip : SV_POSITION; float2 uv : TEXCOORD0; nointerpolation float4 feuille : TEXCOORD1; nointerpolation float2 jour : TEXCOORD2; float haut : TEXCOORD3; };
        static const int CONIFERES = 0, MELEZES = 1, FEUILLUS = 2;

        V Planter(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
        {
            V o = (V)0; o.clip = float4(2, 2, 2, 1); uint colonnes = (uint)_ArbresCadre.z; int niveau = (int)_Arbres.y;
            int2 ij = int2(_ArbresCadre.xy) + int2(rang % colonnes, rang / colonnes), place = ij * (1 << niveau); int ou = ij.x | ij.y, persiste = ou == 0 ? 8 : firstbitlow((uint)ou);
            // Une place impaire s'efface avant le niveau suivant. Une place qui reste longtemps s'écarte d'autant plus de la grille : à aucun niveau elle ne s'y range.
            float2 h2 = Hasard2(float2(place) + 0.5); float reste = persiste == 0 ? 1.0 - smoothstep(0.25, 1.0, _Arbres.z) : 1.0; if (reste <= 0.0) return o;
            float2 km = (float2(place) + (h2 - 0.5) * 0.92 * (float)(1 << min(niveau + persiste, 3))) * _Arbres.x, uv = VersLeCadre(km); if (any(uv < 0.0) || any(uv > 1.0)) return o;
            // Ni en mer, ni dans un bourg.
            uint lieu = LieuDe(uv); if (lieu == 0 || AuBourg(km, lieu) < 0.98 + 0.22 * h2.x) return o;
            // Une frontière et le bord d'une terre choisie se lisent entre les arbres : aucun n'y met ni son pied ni sa cime.
            float trace = 1.0 - _TerreSeule; float2 cime = uv + float2(0.0, 0.55 * _Arbres.w * _TerreCadre.w);
            if (trace > 0.5 && min(ALaFrontiere(uv), ALaFrontiere(cime)) < max(0.45, 1.6 * _TerreVue.x)) return o;
            if (trace > 0.5 && _TerreChoisis.x > 0.0 && min(ALaMarque(uv), ALaMarque(cime)) < _TerreVue.x * (clamp(MARQUE_KM / _TerreVue.x, MARQUE_PX, MARQUE_MAX_PX) + BORD_DE_LA_MARQUE_PX) + 0.25 * _Arbres.w) return o;
            float2 rives = AuxRives(uv); float demi; if (rives.x < 0.12 || (rives.y < 1.5 && AuCours(km, 0.0, demi) < 0.14)) return o;
            float2 pente; float h = ReliefDePres(km, pente); if (Ete(uv, h) < ETE_DES_ARBRES + 1.5 * (h2.y - 0.5)) return o;
            float3 temps = Temps(uv, h); Place p = NoterIci(km, uv, h, length(pente), temps.z, rives.y, 0.05);
            Couvert c = Partager(p.notes, LireLesSeuils(uv), float4(0.02, 0.012, 0.02, 0.05)); float tirage = Hasard(float2(place) + 211.5);
            // Un arbre par place de bois ; quelques-uns dans les landes, une haie ou un verger dans les prés et les champs.
            float bois = c.bois + 0.10 * c.landes * saturate((temps.z - 0.3) / 0.3) + 0.05 * c.pres + 0.018 * c.champs; if (tirage >= bois) return o;
            float seul = 1.0 - c.bois, hasard = Hasard(float2(place) + 97.5), froid = saturate((8.2 - temps.y) / 3.5 + 0.5 * (p.courts.g - 0.5));
            int sorte = Hasard(float2(place) + 31.5) < froid * (1.0 - seul) ? (temps.y < 3.2 && hasard > 0.62 ? MELEZES : CONIFERES) : FEUILLUS;
            float4 forme = _Formes[(int)_Sortes[sorte].x + (int)(hasard * _Sortes[sorte].y)];
            float taille = _Arbres.w * reste * lerp(0.72, 1.18, h2.y) * (sorte == FEUILLUS ? 0.92 : 1.12) * lerp(1.0, 0.8, seul);
            // L'année de ses feuilles, avancée au chaud et retardée au froid ; tous ne changent pas le même jour.
            float jour = fmod(_TerreDate.w + clamp((temps.y - 10.8) * 6.0, -40.0, 60.0) + 365.0, 365.0) + 30.0 * (hasard - 0.5); bool nu = sorte != CONIFERES && (jour < 104.0 || jour > 318.0);
            float3 vert = sorte == CONIFERES ? TEINTE(62, 80, 54) : sorte == MELEZES ? TEINTE(106, 122, 62) : lerp(TEINTE(92, 112, 52), TEINTE(74, 98, 50), h2.x);
            if (sorte != CONIFERES)
            {
                vert = lerp(vert * float3(1.25, 1.22, 0.9), vert, smoothstep(112.0, 158.0, jour)); float3 roux = sorte == MELEZES ? TEINTE(188, 146, 70) : h2.x > 0.6 ? TEINTE(154, 104, 58) : h2.x > 0.25 ? TEINTE(166, 134, 70) : TEINTE(126, 82, 54);
                vert = nu ? lerp(TEINTE(134, 124, 112), TEINTE(108, 88, 70), saturate(0.5 + 1.6 * (p.courts.r - 0.5) + 0.5 * (h2.x - 0.5))) : lerp(vert, roux, smoothstep(258.0, 288.0, jour));
            }
            vert = lerp(vert, vert * lerp(float3(1.0, 1.0, 1.0), float3(1.25, 1.12, 0.92), saturate((0.5 - temps.z) / 0.25)), sorte == FEUILLUS ? 1.0 : 0.3);
            // La couleur du pays, comme sur le sol : en bande le long de sa frontière, puis partout quand la vue monte ; et la clarté d'une terre choisie ou survolée.
            float4 teinte = TeinteDuLieu(lieu); float peinte = max(LAVIS * _TerreTraits.z * sqrt(saturate(1.0 - ALaFrontiere(uv) / LargeurDuLisere(_TerreVue.x))), COUVRE * _TerreVue.w);
            if (teinte.a < 0.95) peinte = lerp(LAVE_D_ECLAT, max(peinte, COUVRE_D_ECLAT), _TerreVue.w);
            vert = lerp(vert, Laver(teinte.rgb, vert), peinte * trace) * (1.0 + ECLAIRCIE * trace * (CLARTE_DU_SURVOL * Parmi(lieu, _TerreChoisis.zw) + CLARTE_DE_LA_MARQUE * Parmi(lieu, _TerreChoisis.xy)));
            float neige = smoothstep(1.4, -1.6, temps.x + 2.4 * (p.courts.b - 0.5)) * saturate(temps.z / 0.25);
            // Face à la caméra, debout sur l'écran ; le cliché est celui de la hauteur de vue la plus proche.
            float3 pied = float3(km.x, h * _TerreVue.z, km.y), monde = TransformObjectToWorld(pied), droite = UNITY_MATRIX_V[0].xyz, haut = UNITY_MATRIX_V[1].xyz; float elevation = asin(saturate(normalize(_WorldSpaceCameraPos - monde).y));
            float colonne = elevation < 0.5 * (_Elevations.x + _Elevations.y) ? 0.0 : elevation < 0.5 * (_Elevations.y + _Elevations.z) ? 1.0 : 2.0;
            float2 coin = float2(sommet & 1, sommet >> 1); float penche = hasard > 0.5 ? 1.0 - coin.x : coin.x;
            monde += float3(0, forme.x * taille, 0) + ((coin.x - 0.5) * droite + (coin.y - 0.5) * haut) * taille;
            o.clip = TransformWorldToHClip(monde); o.uv = (float2(colonne, nu ? forme.w : forme.z) + float2(penche, coin.y)) / _Planche.xy;
            o.feuille = float4(vert * lerp(0.82, 1.2, Hasard(float2(place) + 53.5)), hasard > 0.5 ? -1.0 : 1.0);
            o.jour = float2(lerp(0.45, 1.0, _TerreOmbres.SampleLevel(sampler_LinearClamp, VersLeRelief(km), 0)), neige * (sorte == FEUILLUS ? 0.75 : 1.0)); o.haut = coin.y; return o;
        }
        float4 Lire(V i, out float4 normale)
        {
            float4 c = SAMPLE_TEXTURE2D(_Cliches, sampler_Cliches, i.uv); normale = SAMPLE_TEXTURE2D(_Normales, sampler_Cliches, i.uv);
            // Une image réduite n'a plus de trous : ce qu'il reste de feuillage se tient pour plein.
            float2 q = i.uv * _Planche.xy * _Planche.z; float niveau = max(0.0, 0.5 * log2(max(dot(ddx(q), ddx(q)), dot(ddy(q), ddy(q))))); c.a = saturate(c.a * (1.0 + 0.35 * niveau)); return c;
        }
        ENDHLSL
        Pass
        {
            Name "Arbre" Tags { "LightMode" = "UniversalForward" }
            AlphaToMask On
            HLSLPROGRAM
            #pragma vertex Planter
            #pragma fragment Pixel
            half4 Pixel(V i) : SV_Target
            {
                float4 g, c = Lire(i, g); c.a = saturate((c.a - 0.42) / max(fwidth(c.a), 0.08) + 0.5); clip(c.a - 0.1);
                float3 n = normalize(g.xyz * 2.0 - 1.0); n.x *= i.feuille.w; n = normalize(float3(n.x, max(n.y, 0.0) + 0.35, n.z));
                float clarte = dot(c.rgb, float3(0.3, 0.6, 0.1)) / 0.105, creux = lerp(0.42, 1.0, smoothstep(0.05, 0.75, i.haut)) * lerp(0.6, 1.1, g.a);
                float3 couleur = i.feuille.rgb * lerp(1.0, clarte, 0.75) * creux; couleur = lerp(couleur, TEINTE(232, 238, 246), i.jour.y * smoothstep(0.25, 0.8, n.y * lerp(0.5, 1.1, g.a)) * 0.85);
                return half4(couleur * Lumiere(n, i.jour.x), c.a);
            }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly" Tags { "LightMode" = "DepthOnly" }
            ColorMask R
            HLSLPROGRAM
            #pragma vertex Planter
            #pragma fragment Profondeur
            half Profondeur(V i) : SV_Target { float4 g; clip(Lire(i, g).a - 0.42); return i.clip.z; }
            ENDHLSL
        }
    }
}
