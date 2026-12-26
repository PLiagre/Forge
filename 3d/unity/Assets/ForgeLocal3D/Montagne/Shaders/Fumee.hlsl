// Ce qu'ont en commun la fumée d'une cheminée et la flamme d'une torche : des bouffées tournées vers l'œil, rangées dans un tampon
// de foyers (`Fumees`), qui se fondent dans ce qu'elles touchent et s'embrument elles-mêmes, car elles se dessinent après la brume.
#ifndef FORGE_FUMEE_INCLUS
#define FORGE_FUMEE_INCLUS
#include "Montagne.hlsl"
#include "Brume.hlsl"
#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
StructuredBuffer<float4> _Foyers; // d'où elle sort ; le hasard du foyer
float _Bouffees;                  // combien par foyer
float _PartQuiFume;               // la part des foyers allumés ce jour-là, ou l'éclat des torches
float4 _Panache;                  // ce qu'un incendie ajoute à la fumée d'une cheminée : mètres de montée, grosseur, noirceur, prise au vent
float _Epais;                     // ce que la fumée a de plus épais ; à −1, il n'y en a plus
float2 _Chute;                    // une maison qui s'effondre emporte ses foyers : à quelle altitude, de combien déjà

struct Passage { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; float2 coin : TEXCOORD1; nointerpolation float4 vie : TEXCOORD2; }; // âge, opacité, hasard, taille
static const float2 COINS[6] = { float2(-1, -1), float2(1, 1), float2(1, -1), float2(-1, -1), float2(-1, 1), float2(1, 1) };

// Un carré tourné vers l'œil, puis d'un angle sur lui-même.
void Tendre(inout Passage o, float3 centre, float2 coin, float2 taille, float tour)
{
    float s, c; sincos(tour, s, c); float2 q = float2(coin.x * c - coin.y * s, coin.x * s + coin.y * c) * taille;
    float3 vers = normalize(_WorldSpaceCameraPos - centre), droite = normalize(cross(float3(0, 1, 0), vers)), haut = cross(vers, droite);
    o.monde = centre + droite * q.x + haut * q.y; o.coin = coin; o.clip = TransformWorldToHClip(o.monde);
}
// Là où une bouffée touche un toit ou un mur, son bord s'y fond au lieu de s'y couper.
half Fondu(Passage i, float epais)
{
    float2 uv = i.clip.xy / _ScaledScreenParams.xy; float derriere = LinearEyeDepth(SampleSceneDepth(uv), _ZBufferParams);
    return saturate((derriere - LinearEyeDepth(i.clip.z, _ZBufferParams)) / epais);
}
#endif
