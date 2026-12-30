// Ce que les soldats et ce qu'ils portent ont en commun : un homme tel que `FouleDeSoldats` le range, et ses os à l'instant de son geste.
#ifndef FORGE_SOLDATS_INCLUS
#define FORGE_SOLDATS_INCLUS
#include "../../Montagne/Shaders/Montagne.hlsl"

struct Soldat
{
    float4 place;    // où il est ; son cap, en radians
    float4 geste;    // deux images voisines du geste, la part de la seconde ; sa taille
    float4 avant;    // le geste qu'il quitte, de même ; la part du nouveau
    float4 livree;   // la teinte de sa livrée ; la boue qu'il porte, ou, en négatif, ce qu'on voit encore de lui
    float4 drap;     // celle de son second drap ; le sang
    float4 chausses; // celle de ses chausses ; un hasard à lui
    float4 marque;   // le rang de ses armes dans la planche ; la pente du sol vers l'est, vers le nord ; la lueur de qui est choisi
    float4 tenue;    // de combien il penche vers l'est et vers le nord, par mètre de haut
};
struct Montre { uint rang; float fondu; };
StructuredBuffer<Soldat> _Soldats; // tous, dans l'ordre de la bataille
StructuredBuffer<Montre> _Montres; // ceux que cette caméra dessine, rangés par corps et par niveau de détail
int _PremierMontre;                // le premier de cet appel de dessin
Texture2D<float4> _Gestes;         // une ligne par image, trois points par os

// Deux niveaux de détail se fondent : l'un garde les points que l'autre laisse.
void Fondre(half f, float4 ecran) { if (abs(f) < 0.999) { float g = Tamis(ecran); clip(f > 0 ? f - g : f + g); } }

float3x4 LireUnOs(uint os, float3 geste)
{
    uint x = os * 3; uint2 y = (uint2)geste.xy; float3x4 a, b;
    a[0] = _Gestes.Load(uint3(x, y.x, 0)); a[1] = _Gestes.Load(uint3(x + 1, y.x, 0)); a[2] = _Gestes.Load(uint3(x + 2, y.x, 0));
    b[0] = _Gestes.Load(uint3(x, y.y, 0)); b[1] = _Gestes.Load(uint3(x + 1, y.y, 0)); b[2] = _Gestes.Load(uint3(x + 2, y.y, 0));
    return a * (1 - geste.z) + b * geste.z;
}
float3x4 Plier(uint4 os, half4 poids, float4 geste)
{
    float3x4 m = LireUnOs(os.x, geste.xyz) * poids.x;
    if (poids.y > 0.002) m += LireUnOs(os.y, geste.xyz) * poids.y;
    if (poids.z > 0.002) m += LireUnOs(os.z, geste.xyz) * poids.z;
    if (poids.w > 0.002) m += LireUnOs(os.w, geste.xyz) * poids.w;
    return m;
}
float3x3 Tourner(float cap) { float s, c; sincos(cap, s, c); return float3x3(c, 0, s, 0, 1, 0, -s, 0, c); }

// Un point du corps dans le monde : ses os le plient, son cap le tourne, et la pente couche ses pieds sur le sol.
void Placer(Soldat q, float3 position, float3 normale, float3 tangente, uint4 os, half4 poids, out float3 p, out float3 n, out float3 t)
{
    float3x4 m = Plier(os, poids, q.geste); if (q.avant.w < 0.999) m = Plier(os, poids, q.avant) * (1 - q.avant.w) + m * q.avant.w;
    float3x3 r = Tourner(q.place.w); p = mul(r, mul(m, float4(position, 1))) * q.geste.w; p.xz += p.y * q.tenue.xy; p.y += dot(p.xz, q.marque.yz); p += q.place.xyz;
    n = normalize(mul(r, mul((float3x3)m, normale))); t = normalize(mul(r, mul((float3x3)m, tangente)));
}
#endif
