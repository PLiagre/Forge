// Le tronc commun des shaders de la ville de montagne : la saison, l'exposition au ciel, la neige, l'éclairage.
// Les valeurs globales viennent de `Saison` et de `CarteDuCiel` ; elles valent pour tous les objets à la fois.
#ifndef FORGE_MONTAGNE_INCLUS
#define FORGE_MONTAGNE_INCLUS

#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

float4 _MontNeige;          // couverture 0..1 ; épaisseur au sol, en mètres ; fonte 0..1 ; givre 0..1
float4 _MontSaison;         // humidité ; feuilles tombées ; verdeur de l'herbe ; lumière derrière les fenêtres
float4 _MontVent;           // direction xz ; force ; phase en secondes
float4 _MontArbres;         // feuilles encore aux branches ; leur verdeur ; givre ; neige sur les branches
float _MontImage;           // le numéro de l'image, sur soixante-quatre
float _MontMaquette;        // 1 quand une vue du plan est ouverte : la ville pâlit, et seules parlent les teintes de la vue
float4 _CarteDuCielCadre;   // coin x, coin z, un sur la largeur, 1 si la carte est faite
TEXTURE2D(_CarteDuCiel);    // la hauteur de la plus haute surface vue du ciel
TEXTURE2D(_CarteOuverte);   // ce qu'on voit de ciel depuis le sol ; hauteur moyenne alentour ; hauteur du sol
TEXTURE2D(_MontBruit);      // quatre bruits raccordables : 8, 24, 64 et 256 mailles par carreau
SAMPLER(sampler_MontBruit);

// Un tirage par point de l'écran et par image. Il avance par le nombre d'or : quelques images de suite couvrent tout l'intervalle, et
// l'anticrénelage temporel en fait une moyenne, sans trame visible.
float Tamis(float4 ecran) { return frac(InterleavedGradientNoise(ecran.xy, 0) + _MontImage * 0.61803399); }

// Une couleur de maquette : sa seule clarté, resserrée autour d'un gris d'argile. La neige même y reste plus sombre que la plus claire des teintes d'une vue.
half3 Palir(half3 c) { return lerp(c, lerp(dot(c, half3(0.3, 0.59, 0.11)), 0.1, 0.78) * half3(1.04, 1.0, 0.93), _MontMaquette); }

// Deux niveaux de détail se fondent par ce tamis : l'un garde les points que l'autre laisse.
void FondreLeNiveau(float4 ecran)
{
    #if defined(LOD_FADE_CROSSFADE)
    float g = Tamis(ecran); clip(unity_LODFade.x > 0 ? unity_LODFade.x - g : unity_LODFade.x + g);
    #endif
}

half4 Bruit(float2 p, float metres) { return SAMPLE_TEXTURE2D(_MontBruit, sampler_MontBruit, p / metres); }
half4 BruitNiveau(float2 p, float metres, float niveau) { return SAMPLE_TEXTURE2D_LOD(_MontBruit, sampler_MontBruit, p / metres, niveau); }
// Un plan pour lire un bruit sur un mur quelconque sans qu'il s'étire.
float2 PlanDuMur(float3 p) { return float2(p.x * 0.83 + p.z * 0.71, p.y + 0.21 * (p.x - p.z)); }

// 1 à ciel ouvert, 0 sous un abri (avant-toit, étal, arbre) ; le bord est flou, la neige et la pluie dérivent.
half Exposition(float3 p, half jeu)
{
    if (_CarteDuCielCadre.w < 0.5) return 1;
    float2 uv = (p.xz - _CarteDuCielCadre.xy) * _CarteDuCielCadre.z;
    if (any(uv < 0.002) || any(uv > 0.998)) return 1;
    float r = (0.24 + 0.22 * jeu) * _CarteDuCielCadre.z;
    float4 h = float4(SAMPLE_TEXTURE2D_LOD(_CarteDuCiel, sampler_LinearClamp, uv + float2(r, 0.35 * r), 0).r,
                      SAMPLE_TEXTURE2D_LOD(_CarteDuCiel, sampler_LinearClamp, uv + float2(-0.35 * r, r), 0).r,
                      SAMPLE_TEXTURE2D_LOD(_CarteDuCiel, sampler_LinearClamp, uv + float2(-r, -0.35 * r), 0).r,
                      SAMPLE_TEXTURE2D_LOD(_CarteDuCiel, sampler_LinearClamp, uv + float2(0.35 * r, -r), 0).r);
    return dot(saturate((p.y + 0.75 - h) * 2.2), 0.25);
}

// La part du ciel qu'on voit d'un point, sans compter les détails : faible au fond d'une ruelle, entière sur un toit.
half Ouverture(float3 p, half3 n)
{
    if (_CarteDuCielCadre.w < 0.5) return 1;
    float2 uv = (p.xz + n.xz * 0.9 - _CarteDuCielCadre.xy) * _CarteDuCielCadre.z;
    half4 o = SAMPLE_TEXTURE2D_LOD(_CarteOuverte, sampler_LinearClamp, uv, 0);
    half monte = saturate((p.y - o.b) / max(o.g, 1.5));
    half bord = saturate(4 * max(abs(uv.x - 0.5), abs(uv.y - 0.5)) - 1); // hors de la carte, tout est ouvert
    return lerp(lerp(o.r, 1, monte * monte * (3 - 2 * monte)), 1, bord);
}

// Une normale de texture (deux canaux) posée sur une surface sans tangentes : le repère se déduit des dérivées.
half3 NormaleDeTexture(half2 xy, half3 n, float3 p, float2 uv, half force)
{
    half3 t = half3(xy * 2 - 1, 0);
    t.xy *= force;
    t.z = sqrt(saturate(1 - dot(t.xy, t.xy)));
    float3 dp1 = ddx(p), dp2 = ddy(p);
    float2 du1 = ddx(uv), du2 = ddy(uv);
    float3 a = cross(dp2, n), b = cross(n, dp1);
    float3 T = a * du1.x + b * du2.x, B = a * du1.y + b * du2.y;
    float inv = rsqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
    return normalize(T * inv * t.x + B * inv * t.y + n * t.z);
}

// La part de neige sur une surface : ce qui tombe (la saison), ce que la pente retient, ce que l'abri épargne, ce que le
// relief de la matière garde dans ses creux, et des plaques fondues.
half CouvertureDeNeige(float3 p, half nyGrand, half nyFin, half creux, half retenue, half exposition)
{
    half q = _MontNeige.x * retenue * exposition;
    if (q <= 0.004 || nyGrand < 0.02) return 0;
    half4 grand = Bruit(p.xz + p.y * 0.37, 11), petit = Bruit(p.zx - p.y * 0.21, 2.3);
    half tache = grand.r * 0.5 + grand.g * 0.2 + petit.g * 0.18 + petit.b * 0.12;
    half pente = smoothstep(0.24, 0.80, lerp(nyGrand, nyFin, 0.7));
    // Plus la pente est raide, plus la matière décide : la neige se cale dans ses creux et laisse ses arêtes nues.
    half charge = q * 1.5 - 0.5 + (tache - 0.5) * (1.35 - 0.55 * q) + (pente - 1) * 1.4 + (creux - 0.5) * lerp(0.95, 0.3, pente);
    return smoothstep(0.0, 0.24, charge) * smoothstep(0.02, 0.2, nyGrand);
}

struct Matiere
{
    half3 couleur, normale, emission;
    half rugosite, occlusion, metal;
    half plancher; // ce qui reste de lumière au fond d'un contact ; 0, comme partout
    half peinte;   // 1 si une vue du plan l'a peinte : la maquette ne la pâlit pas
};

// La neige sur une matière : elle blanchit, arrondit, et rend mate. La fonte noircit ce qui l'entoure. Mince, elle laisse
// deviner le dessin de dessous (`dessin`, 1 où rien ne creuse).
void Enneiger(inout Matiere m, float3 p, half3 nGrand, half couverture, half exposition, half dessin)
{
    half vers = saturate(nGrand.y * 1.6 + 0.25); // l'eau reste sur ce qui regarde le ciel ; un mur sèche
    half fonte = _MontNeige.z * exposition * vers;
    half mouille = saturate(max(_MontSaison.x * exposition * vers, fonte * (1 - couverture)));
    m.couleur *= 1 - 0.42 * mouille;
    m.rugosite = lerp(m.rugosite, m.rugosite * 0.62, mouille);
    if (couverture <= 0.001) return;
    half4 grain = Bruit(p.xz + p.y * 0.5, 1.7);
    half3 n = normalize(nGrand + half3(grain.g - 0.5, 0, grain.b - 0.5) * 0.35);
    half3 neige = lerp(half3(0.54, 0.585, 0.65), half3(0.73, 0.76, 0.805), saturate(couverture * 0.7 + grain.r * 0.4)) * lerp(0.62, 1, dessin);
    // Sur un toit raide elle reste mince : la couverture transparaît, et de loin le toit garde sa teinte.
    m.couleur = lerp(m.couleur, neige, couverture * lerp(0.66, 1, smoothstep(0.5, 0.95, nGrand.y)));
    m.normale = normalize(lerp(m.normale, n, couverture * 0.85));
    m.rugosite = lerp(m.rugosite, 0.62 + 0.2 * grain.b, couverture);
    m.metal *= 1 - couverture;
    m.occlusion = lerp(m.occlusion, 1, couverture * 0.5);
    m.emission *= 1 - couverture;
}

// L'éclairage d'une matière : soleil et ombres, lumières proches, ciel borné par ce qu'on en voit d'ici.
half3 Eclairer(Matiere m, float3 p, float4 clip, half ouverture)
{
    InputData d = (InputData)0;
    d.positionWS = p;
    d.positionCS = clip;
    d.normalWS = m.normale;
    d.viewDirectionWS = GetWorldSpaceNormalizeViewDir(p);
    d.shadowCoord = TransformWorldToShadowCoord(p);
    d.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(clip);
    d.shadowMask = half4(1, 1, 1, 1);
    // Au fond d'une rue, la lumière du ciel vient d'en haut, et les murs se renvoient celle du soleil.
    half3 ciel = SampleSH(m.normale), zenith = SampleSH(half3(0, 1, 0));
    d.bakedGI = lerp(zenith * 0.65, ciel, 0.35 + 0.65 * ouverture) * lerp(0.42, 1, ouverture) + _MainLightColor.rgb * (0.17 * (1 - ouverture) * (0.75 - 0.25 * m.normale.y));
    m.couleur = lerp(Palir(m.couleur), m.couleur, m.peinte); m.emission *= 1 - _MontMaquette;
    SurfaceData s = (SurfaceData)0;
    s.albedo = m.couleur;
    s.metallic = m.metal;
    s.smoothness = 1 - m.rugosite;
    s.occlusion = m.occlusion * lerp(0.75, 1, ouverture);
    s.emission = m.emission;
    s.alpha = 1;
    // Au fond d'un contact, il revient toujours un peu de la lumière d'alentour.
    return max(UniversalFragmentPBR(d, s).rgb, m.couleur * d.bakedGI * max(m.plancher, 0.26) + m.emission);
}

#endif
