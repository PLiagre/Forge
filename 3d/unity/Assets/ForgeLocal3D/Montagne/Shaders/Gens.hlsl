// Ce que les corps et ce qu'ils tiennent ont en commun : un passant, et la matrice d'un os à l'instant de son geste.
#ifndef FORGE_GENS_INCLUS
#define FORGE_GENS_INCLUS

// Un passant, tel que `FouleDeMontagne` le range.
struct Passant
{
    float4 place;      // où il est ; son cap, en radians
    float4 geste;      // deux images voisines du geste, la part de la seconde ; sa taille
    float4 avant;      // le geste qu'il quitte, de même ; la part du nouveau
    float4 teintes[4]; // chaperon, robe, chausses, cheveux : leur teinte ; en w : la boue, la maigreur, le hasard, le fondu
};
StructuredBuffer<Passant> _Passants;
int _Premier;              // le premier passant de cet appel de dessin
Texture2D<float4> _Gestes; // une ligne par image, trois points par os

// Deux niveaux de détail se fondent : l'un garde les points que l'autre laisse.
void Fondre(uint rang, float4 ecran) { half f = _Passants[rang].teintes[3].w; if (f < 0.999) { float g = Tamis(ecran); clip(f > 0 ? f - g : f + g); } }

float3x4 LireUnOs(uint os, float3 geste)
{
    uint x = os * 3; uint2 y = (uint2)geste.xy; float3x4 a, b;
    a[0] = _Gestes.Load(uint3(x, y.x, 0)); a[1] = _Gestes.Load(uint3(x + 1, y.x, 0)); a[2] = _Gestes.Load(uint3(x + 2, y.x, 0));
    b[0] = _Gestes.Load(uint3(x, y.y, 0)); b[1] = _Gestes.Load(uint3(x + 1, y.y, 0)); b[2] = _Gestes.Load(uint3(x + 2, y.y, 0));
    return a * (1 - geste.z) + b * geste.z;
}

float3x3 Tourner(float cap) { float s, c; sincos(cap, s, c); return float3x3(c, 0, s, 0, 1, 0, -s, 0, c); }

#endif
