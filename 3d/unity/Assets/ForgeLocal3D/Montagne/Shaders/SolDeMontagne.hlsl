// Le sol de la ville de montagne : sa hauteur, ce que le passage en fait (ornières, boue, neige tassée), sa neige.
// La hauteur et les masques sont des textures faites par `SolDeMontagne` ; le petit relief se calcule ici, le même pour le
// sommet qui le soulève et pour le pixel qui l'éclaire.
#ifndef FORGE_SOL_DE_MONTAGNE_INCLUS
#define FORGE_SOL_DE_MONTAGNE_INCLUS
#include "Montagne.hlsl"

float4 _SolCadre;      // coin x, coin z, un sur la largeur, largeur en mètres
float4 _SolGrille;     // côté de la texture de hauteur ; portée du relief fin, en mètres
float4 _SolCouches[32];
TEXTURE2D_FLOAT(_SolHauteur);
TEXTURE2D(_SolMasques); // passage ; pavé ; distance à l'axe de la rue, sur 6 m ; terre travaillée

float2 CoordonneeDuSol(float2 xz) { return (xz - _SolCadre.xy) * _SolCadre.z; }

float HauteurDuSol(float2 xz) { return SAMPLE_TEXTURE2D_LOD(_SolHauteur, sampler_LinearClamp, CoordonneeDuSol(xz), 0).r; }

// La hauteur lissée (B-spline cubique, quatre lectures) : l'éclairage ne montre pas la grille.
float HauteurLisse(float2 xz)
{
    float2 g = CoordonneeDuSol(xz) * _SolGrille.x - 0.5, i = floor(g), f = g - i, f2 = f * f, f3 = f2 * f;
    float2 w0 = (1 - 3 * f + 3 * f2 - f3) / 6, w1 = (4 - 6 * f2 + 3 * f3) / 6, w3 = f3 / 6, w2 = 1 - w0 - w1 - w3;
    float2 s0 = w0 + w1, s1 = w2 + w3, t0 = (i - 0.5 + w1 / s0) / _SolGrille.x, t1 = (i + 1.5 + w3 / s1) / _SolGrille.x;
    float a = SAMPLE_TEXTURE2D_LOD(_SolHauteur, sampler_LinearClamp, float2(t0.x, t0.y), 0).r, b = SAMPLE_TEXTURE2D_LOD(_SolHauteur, sampler_LinearClamp, float2(t1.x, t0.y), 0).r;
    float c = SAMPLE_TEXTURE2D_LOD(_SolHauteur, sampler_LinearClamp, float2(t0.x, t1.y), 0).r, d = SAMPLE_TEXTURE2D_LOD(_SolHauteur, sampler_LinearClamp, float2(t1.x, t1.y), 0).r;
    return (a * s0.x + b * s1.x) * s0.y + (c * s0.x + d * s1.x) * s1.y;
}

// La couleur de l'herbe, verte ou sèche, du pied à la pointe : le sol et les brins (`Herbe.shader`) se la partagent.
half3 TeinteDeLHerbe(half vert, half haut)
{
    return lerp(lerp(half3(0.175, 0.128, 0.062), half3(0.34, 0.265, 0.13), haut), lerp(half3(0.052, 0.078, 0.019), half3(0.135, 0.165, 0.045), haut), vert);
}
half VerdeurIci(half4 large, half4 moyen) { return saturate(_MontSaison.z * 1.5 + (large.g - 0.5) * 1.1 + (moyen.r - 0.5) * 0.7); }

struct Pas
{
    half passage, pave, labour, orniere, neige, tasse, exposition;
    float leve; // ce que le relief fin ajoute au sol, en mètres
};

// `finesse` : la distance entre deux lectures voisines, en mètres. Un bruit plus fin qu'elle se lit lissé : la maille du
// sol ne se hérisse pas, et le lointain ne grouille pas.
Pas Fouler(float2 xz, float y, float finesse)
{
    Pas s;
    float niveau = log2(max(finesse, 0.001) * 256);
    half4 m = SAMPLE_TEXTURE2D_LOD(_SolMasques, sampler_LinearClamp, CoordonneeDuSol(xz), 0);
    half4 large = BruitNiveau(xz, 13, niveau - 3.7), moyen = BruitNiveau(xz, 3.4, niveau - 1.77), fin = BruitNiveau(xz, 0.95, niveau + 0.07);
    s.pave = saturate((m.g - 0.5) * 2.4 + 0.5 + (moyen.g - 0.5) * 0.9);
    s.passage = saturate(m.r + ((moyen.r - 0.5) * 0.5 + (moyen.g - 0.5) * 0.22 + (large.b - 0.5) * 0.25) * smoothstep(0.02, 0.35, m.r) * (1.2 - m.r) + (fin.g - 0.5) * 0.12 * m.r);
    s.labour = m.a;
    // Deux ornières à l'écartement d'une charrette ; elles serpentent, se perdent, se doublent par endroits.
    float d = m.b * 6, ecart = 0.70 + 0.26 * (large.g - 0.5) + 0.12 * (moyen.r - 0.5);
    float t1 = (d - ecart) / 0.12, t2 = (d - ecart * 1.5) / 0.1;
    half trace = exp(-t1 * t1) + 0.5 * exp(-t2 * t2) * smoothstep(0.45, 0.6, large.r);
    s.orniere = trace * smoothstep(0.35, 0.8, m.r) * (1 - s.pave) * smoothstep(0.2, 0.5, moyen.r + 0.12);
    s.exposition = Exposition(float3(xz.x, y, xz.y), moyen.g);
    // La neige : intacte loin des pas, repoussée au bord du chemin, tassée et trouée là où l'on marche.
    half bord = smoothstep(0.08, 0.3, s.passage) * (1 - smoothstep(0.35, 0.65, s.passage));
    s.tasse = smoothstep(0.2, 0.62, s.passage);
    half trouee = smoothstep(0.38, 0.6, large.r * 0.42 + large.g * 0.2 + moyen.r * 0.3 + moyen.g * 0.08);
    half epaisse = lerp((1 + 0.28 * bord) * (0.72 + 0.56 * large.r), 0.5 * trouee * (1.15 - 0.55 * s.passage), s.tasse) * s.exposition;
    epaisse *= 1 - 0.85 * s.orniere;
    s.neige = saturate(epaisse * smoothstep(0, 0.65, _MontNeige.x));
    float foulees = ((fin.g - 0.5) * 0.035 + (moyen.b - 0.5) * 0.03) * s.tasse;
    s.leve = _MontNeige.y * s.neige * lerp(0.85 + 0.3 * moyen.r, 0.5, s.tasse) - 0.08 * s.orniere - 0.03 * s.passage * (1 - s.pave) + foulees * (1 - 0.8 * s.pave)
           + s.labour * 0.09 * (sin(dot(xz, float2(0.31, 0.95)) * 8.6 + large.g * 2.5) * 0.5 + 0.5);
    return s;
}
#endif
