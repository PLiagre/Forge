// Ce qu'ont en commun un arbre vu de près (`Arbre.shader`) et son cliché vu de loin (`ArbreLoin.shader`) : la saison de ses
// feuilles, la neige et le givre, la lumière qui traverse. Les arbres sont rangés dans un tampon (`Foret`).
#ifndef FORGE_FEUILLAGE_INCLUS
#define FORGE_FEUILLAGE_INCLUS
#include "Montagne.hlsl"

// Le seuil de découpe d'un feuillage. De près, le bord net d'une feuille ; de loin, l'image réduite n'a plus de trous, et une
// carte entière passerait pour une feuille géante : on la crible alors au hasard, et l'anticrénelage temporel en fait un voile.
half Seuil(float4 ecran, float niveau, half net) { return lerp(net, lerp(0.12, 0.9, Tamis(ecran)), saturate(niveau * 0.8 - 0.25)); }

#ifndef FORGE_SANS_ARBRES
struct ArbrePlante
{
    float3 ou; float taille;
    float2 tour;     // cosinus et sinus de son lacet
    float hasard;    // de 0 à 1, à lui, plus la densité du bois autour, sur huit rangs : `Hasard` et `Serre` les séparent
    float marque;    // le rang de son essence, plus la moitié de son fondu : 0 absent, 1 entier
};
StructuredBuffer<ArbrePlante> _Arbres;
float Hasard(ArbrePlante a) { return frac(a.hasard); }
float Serre(ArbrePlante a) { return floor(a.hasard) / 7; }
// Ce qui reste de lumière à cette hauteur d'un arbre (0 au pied, 1 à la cime) dans un bois plus ou moins serré.
half JourDuBois(half haut, half serre) { return lerp(1, smoothstep(-0.12, 0.95, haut), serre * 0.82); }

float4 _MontArbres;         // feuilles encore aux branches ; leur verdeur ; givre ; neige sur les branches
float4 _EssenceRoux[32];    // la couleur d'automne ; 1 si l'essence perd ses feuilles
float4 _EssenceOr[32];      // l'autre bout de sa palette ; libre
float4 _EssenceForme[32];   // hauteur du milieu du cliché ; demi-côté du cliché ; rangée du cliché ; libre

float3 Tourner(float3 p, float2 t) { return float3(p.x * t.x + p.z * t.y, p.y, -p.x * t.y + p.z * t.x); }

// Un arbre qui change de niveau de détail se tamise : ses points s'effacent d'un côté quand ils paraissent de l'autre.
void Tamiser(float4 ecran, float fondu)
{
    float g = Tamis(ecran); // il change à chaque image : l'anticrénelage temporel le fond
    clip(fondu >= 0 ? fondu - g - 0.001 : 1 + fondu <= g ? 1 : -1);
}

// La couleur d'une feuille ou d'un bois ce jour-là. On reconnaît la feuille à son vert : le bois garde sa couleur.
half3 Saisonner(half3 c, half hasard, uint essence, half carte)
{
    half feuille = saturate((c.g * 1.06 - max(c.r, c.b)) * 14);
    half clarte = dot(c, half3(0.3, 0.6, 0.1));
    half4 roux = _EssenceRoux[essence];
    half3 automne = lerp(roux.rgb, _EssenceOr[essence].rgb, saturate(hasard * 0.75 + carte * 0.25)) * clarte * 9;
    c = lerp(clarte * half3(1.12, 1.0, 0.88), c, max(feuille, 0.45)); // une écorce est grise plus que rousse
    half3 vert = c * lerp(half3(0.72, 0.8, 0.75), half3(1.15, 1.05, 0.8), hasard);
    // Tous ne jaunissent pas le même jour.
    half verdeur = saturate((_MontArbres.y + (frac(hasard * 5.17) - 0.5) * 0.45) * 1.6);
    return lerp(c, lerp(vert, automne, roux.a * (1 - verdeur)), feuille);
}

// La neige se pose sur ce qui regarde le ciel ; le givre blanchit tout, plus haut et plus dehors d'abord.
void Blanchir(inout half3 c, half3 n, float3 p, half hasard, half dehors, half fin)
{
    half4 b = Bruit(p.xz + p.y * 0.7, 5.3);
    half neige = _MontArbres.w * lerp(0.12, 1.15, frac(hasard * 3.17)) * smoothstep(0.1, 0.7, n.y + (b.g - 0.5) * 1.1 + (dehors - 0.6) * 0.5);
    // Un arbre sur deux est pris par le givre ; l'autre reste sombre.
    half givre = _MontArbres.z * saturate(0.1 + 0.9 * dehors) * lerp(0.08, 0.9, smoothstep(0.35, 0.75, frac(hasard * 7.31))) * lerp(0.6, 1.1, b.b) * fin;
    c = lerp(c, half3(0.66, 0.70, 0.765), saturate(max(neige * 0.9, givre)));
}

// La lumière dans un feuillage : le soleil l'enveloppe et le traverse, le ciel y entre par-dessus.
half3 EclairerFeuillage(half3 couleur, half3 n, float3 p, half lumiere, half ombre)
{
    half3 v = GetWorldSpaceNormalizeViewDir(p);
    half3 soleil = _MainLightColor.rgb * ombre, l = _MainLightPosition.xyz;
    half face = saturate((dot(n, l) + 0.3) / 1.3), travers = pow(saturate(dot(-v, l) * 0.5 + 0.5), 3) * 0.55;
    half3 r = couleur * soleil * (face * lerp(0.45, 1, lumiere) + travers * lumiere) + couleur * SampleSH(n) * lerp(0.25, 1.0, lumiere);
    return r;
}

float3 Balancer(float3 p, half plie, float hasard)
{
    float t = _MontVent.w * 1.4 + hasard * 40 + dot(p.xz, float2(0.13, 0.17));
    float2 s = _MontVent.xy * (sin(t) * 0.6 + 0.4) + float2(sin(t * 2.7 + p.y), cos(t * 3.1 + p.y * 1.3)) * 0.35;
    p.xz += s * plie * plie * _MontVent.z * 0.11;
    return p;
}
#endif
#endif
