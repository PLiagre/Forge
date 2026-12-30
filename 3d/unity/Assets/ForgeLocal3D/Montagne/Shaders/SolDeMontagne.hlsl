// Le sol de la ville de montagne : sa hauteur, ce que le passage en fait (ornières, boue, neige tassée), sa neige.
// La hauteur et les masques sont des textures faites par `SolDeMontagne` ; le petit relief se calcule ici, le même pour le
// sommet qui le soulève et pour le pixel qui l'éclaire.
#ifndef FORGE_SOL_DE_MONTAGNE_INCLUS
#define FORGE_SOL_DE_MONTAGNE_INCLUS
#include "Montagne.hlsl"

float _SolConstruire;    // 1 en mode construction : le sol dit ce que le monde en permet
TEXTURE2D(_SolABatir);   // sol libre ; pente refusée ; déjà pris

float4 _SolCadre;      // coin x, coin z, un sur la largeur, largeur en mètres
float4 _SolGrille;     // côté de la texture de hauteur ; portée du relief fin, en mètres
float4 _SolCouches[32];
TEXTURE2D_FLOAT(_SolHauteur);
TEXTURE2D(_SolMasques); // passage ; pavé ; distance à l'axe de la rue, sur 6 m, ou, au-delà de 1, le tirage de la lanière ; terre travaillée
TEXTURE2D(_SolCultures); // chaume ; semis ; sous-bois ; sens des sillons, sur un demi-tour
TEXTURE2D(_Pietine);     // là où une armée a passé : ses pas ; son sang (`Pietinement`)
float _SolCheminsNets;    // 1 quand la distance à l'axe porte son côté : elle seule dessine alors le bord d'un chemin
float4 _PietineCadre;    // coin x, coin z, un sur la largeur, un sur la profondeur ; nul hors d'une bataille
float4 _MontChamps;      // hauteur des blés ; leur or ; la part des lanières fauchées ; la part labourée et semée depuis
float4 _MontTerres;      // les fleurs des prés ; ce que les bêtes ont tondu des hautes herbes ; la neige que le vent n'a pas prise aux prés

float2 CoordonneeDuSol(float2 xz) { return (xz - _SolCadre.xy) * _SolCadre.z; }

// Ce qu'une armée a laissé ici : ses pas, puis son sang, de 0 à 1.
half2 Pietine(float2 xz)
{
    float2 uv = (xz - _PietineCadre.xy) * _PietineCadre.zw; if (_PietineCadre.z <= 0 || any(uv != saturate(uv))) return 0;
    return SAMPLE_TEXTURE2D_LOD(_Pietine, sampler_LinearClamp, uv, 0).rg;
}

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
    return lerp(lerp(half3(0.135, 0.105, 0.055), half3(0.265, 0.212, 0.112), haut), lerp(half3(0.052, 0.078, 0.019), half3(0.135, 0.165, 0.045), haut), vert);
}
half VerdeurIci(half4 large, half4 moyen) { return saturate(_MontSaison.z * 1.5 + (large.g - 0.5) * 1.1 + (moyen.r - 0.5) * 0.7); }

// Le passage d'un chemin, taillé par sa distance à l'axe, `flou` en déplaçant le bord. Lue telle quelle, une image d'un point tous les
// mètre et demi lui ferait des dents.
half PassageNet(half4 m, float flou)
{
    float d = abs(m.b) * 6; return m.r * lerp(1, lerp(smoothstep(2.4, 1.4, d + flou), 1, smoothstep(5.2, 5.8, d)), _SolCheminsNets);
}

// ---------- Un champ, lanière par lanière ; `m` et `k` : les masques et les cultures à cet endroit ----------
half Cultive(half4 m, half4 k) { return saturate((m.b - 1) * 40) * max(max(k.r, k.g), m.a) * saturate(1 - m.r * 6); }
half Laniere(half4 m) { return saturate((m.b - 1.05) / 0.9); } // un tirage de 0 à 1, le même d'un bout à l'autre d'une lanière
// La faux et la charrue finissent une lanière, puis vont à la suivante : 1 là où elles sont passées, quand `part` est faite.
half Avance(half part, half laniere, float2 xz) { return smoothstep(-0.05, 0.05, part * 1.3 - 0.15 - lerp(laniere, BruitNiveau(xz, 61, 0).r, 0.12)); }
// Ce qui est debout, de 0 à 1 ; froment, seigle et avoine n'ont ni la même hauteur, ni le même or, ni le même jour.
half Debout(half cultive, half laniere, float2 xz) { return _MontChamps.x * cultive * lerp(0.8, 1.1, frac(laniere * 5.3)) * (1 - Avance(_MontChamps.z, laniere, xz)); }
// La paille coupée, dorée à la moisson, grisonne quand l'herbe passe.
half VieillesseDeLaPaille() { return saturate(1.5 - _MontSaison.z * 2.3); }
half3 VieillirLaPaille(half3 c) { half vieux = VieillesseDeLaPaille(); return lerp(c, dot(c, 0.333) * half3(1.0, 0.95, 0.78), vieux * 0.8) * lerp(1, 0.78, vieux); }
half3 TeinteDesBles(half laniere, half haut)
{
    half mur = saturate(_MontChamps.y * 1.6 - 0.6 * frac(laniere * 9.1));
    return lerp(lerp(half3(0.052, 0.080, 0.016), half3(0.125, 0.168, 0.036), haut), lerp(half3(0.27, 0.185, 0.062), half3(0.53, 0.385, 0.15), haut), mur) * lerp(half3(0.86, 0.92, 0.92), half3(1.12, 1.05, 0.96), frac(laniere * 3.7));
}

struct Pas
{
    half passage, pave, labour, orniere, neige, tasse, exposition, chaume, semis, sousBois;
    half cultive, laniere; // la force d'un champ, son tirage
    half rang; // 1 sur la crête d'un rang de culture, 0 au creux
    half foule, sang; // là où une armée a passé ; là où l'on est tombé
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
    s.cultive = Cultive(m, SAMPLE_TEXTURE2D_LOD(_SolCultures, sampler_LinearClamp, CoordonneeDuSol(xz), 0)); s.laniere = Laniere(m); m.r = PassageNet(m, (moyen.g - 0.5) * 0.9 + (fin.r - 0.5) * 0.4); m.b = min(abs(m.b), 1);
    // Les pas d'une armée, à peine plus lourds ici que là ; ce qu'ils font de l'herbe, `Sol.shader` le dit.
    half2 pas = Pietine(xz); s.foule = saturate(pas.x + (moyen.r - 0.5) * 0.3 * saturate(pas.x * 4)); s.sang = smoothstep(0.24, 0.8, pas.y + (fin.g - 0.5) * 0.5 * saturate(pas.y * 6)) * 0.8;
    // Un chemin de campagne se reconnaît à son passage, la moitié de celui d'une rue : on y trace deux roues, l'herbe reste entre.
    float axe = m.b * 6 + (moyen.r - 0.5) * 0.35, roue = (axe - 0.8) / 0.36;
    half chemin = smoothstep(0.24, 0.4, m.r) * smoothstep(0.66, 0.56, m.r) * smoothstep(3.6, 2.8, axe) * smoothstep(0.1, 0, m.g);
    m.r = lerp(m.r, max(exp(-roue * roue) * 0.98, m.r * (0.42 + 0.5 * large.b)), chemin);
    s.pave = saturate((m.g - 0.5) * 2.4 + 0.5 + (moyen.g - 0.5) * 0.9);
    s.passage = saturate(m.r + ((moyen.r - 0.5) * 0.5 + (moyen.g - 0.5) * 0.22 + (large.b - 0.5) * 0.25) * smoothstep(0.02, 0.35, m.r) * (1.2 - m.r) + (fin.g - 0.5) * 0.12 * m.r);
    s.labour = m.a;
    half4 culture = SAMPLE_TEXTURE2D_LOD(_SolCultures, sampler_LinearClamp, CoordonneeDuSol(xz), 0);
    // De la moisson aux labours d'automne, toute lanière est un chaume.
    half attend = saturate(s.cultive * 12) * (1 - Avance(_MontChamps.w, frac(s.laniere * 7.3), xz));
    s.chaume = lerp(culture.r, max(culture.r, s.cultive), attend); s.semis = culture.g * (1 - attend); s.labour = lerp(s.labour, min(s.labour, 0.16 * s.cultive), attend); s.sousBois = saturate(culture.b + (moyen.r - 0.5) * 0.7 * smoothstep(0.05, 0.5, culture.b));
    // Le sens des sillons se lit sans mélange : entre deux champs, une moyenne d'angles ne voudrait rien dire.
    float sens = SAMPLE_TEXTURE2D_LOD(_SolCultures, sampler_PointClamp, CoordonneeDuSol(xz), 0).a * PI, travers = dot(xz, float2(-sin(sens), cos(sens)));
    s.rang = 0.5 + 0.5 * sin(travers * (s.chaume + s.semis > 0.4 ? 21 : 8.6) + large.g * 2.5) * saturate(1.6 - finesse * 5);
    // Deux ornières à l'écartement d'une charrette ; elles serpentent, se perdent, se doublent par endroits.
    float d = m.b * 6, ecart = 0.70 + 0.26 * (large.g - 0.5) + 0.12 * (moyen.r - 0.5);
    float t1 = (d - ecart) / 0.12, t2 = (d - ecart * 1.5) / 0.1;
    half trace = exp(-t1 * t1) + 0.5 * exp(-t2 * t2) * smoothstep(0.45, 0.6, large.r);
    s.orniere = trace * smoothstep(0.35, 0.8, m.r) * (1 - s.pave) * smoothstep(0.2, 0.5, moyen.r + 0.12) * lerp(1, 0.6, chemin);
    s.exposition = Exposition(float3(xz.x, y, xz.y), moyen.g);
    // La neige : intacte loin des pas, repoussée au bord du chemin, tassée et trouée là où l'on marche.
    half bord = smoothstep(0.08, 0.3, s.passage) * (1 - smoothstep(0.35, 0.65, s.passage));
    half marche = max(s.passage, s.foule); s.tasse = smoothstep(0.2, 0.62, marche + (fin.g - 0.5) * 0.4 * saturate(s.foule * 4));
    half trouee = smoothstep(0.38, 0.6, large.r * 0.42 + large.g * 0.2 + moyen.r * 0.3 + moyen.g * 0.08);
    half epaisse = lerp((1 + 0.28 * bord) * (0.72 + 0.56 * large.r), 0.5 * trouee * (1.15 - 0.55 * marche), s.tasse) * s.exposition;
    epaisse *= 1 - 0.85 * s.orniere;
    // Une neige pleine a reneigé sur les roues : le chemin se devine par bouts.
    epaisse = max(epaisse, chemin * _MontTerres.z * 0.85 * smoothstep(0.42, 0.56, large.g * 0.6 + moyen.b * 0.4) * s.exposition);
    // Le vent la prend aux prés découverts et la pose dans les creux : par endroits l'herbe et les sillons percent.
    // Deux échelles tournées l'une contre l'autre : vues de haut, les plaques ne se répètent pas.
    half vent = BruitNiveau(xz, 83, niveau - 6.4).r * 0.5 + BruitNiveau(float2(dot(xz, float2(0.81, 0.59)), dot(xz, float2(-0.59, 0.81))), 137, niveau - 7.1).g * 0.5;
    half autre = BruitNiveau(float2(dot(xz, float2(0.34, -0.94)), dot(xz, float2(0.94, 0.34))), 31, niveau - 4.9).r;
    half nu = smoothstep(0.47, 0.62, vent * 0.5 + autre * 0.18 + large.g * 0.17 + moyen.r * 0.15 + 0.1 * s.passage - 0.075 * _MontTerres.z);
    epaisse *= 1 - 0.93 * nu * (1 - s.tasse);
    s.neige = saturate(epaisse * smoothstep(0, 0.65, _MontNeige.x));
    float foulees = ((fin.g - 0.5) * 0.035 + (moyen.b - 0.5) * 0.03) * s.tasse;
    s.leve = _MontNeige.y * s.neige * lerp(0.85 + 0.3 * moyen.r, 0.5, s.tasse) - 0.08 * s.orniere - 0.03 * marche * (1 - s.pave) + foulees * (1 - 0.8 * s.pave)
           + 0.09 * s.labour * s.rang + 0.05 * s.sousBois * (moyen.b - 0.3);
    return s;
}
#endif
