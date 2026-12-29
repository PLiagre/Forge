// La terre de la carte, telle que tout ce qui s'y dessine la lit : le sol (`CarteRelief.shader`), les arbres et les maisons. Une même
// fonction dit la hauteur du sol, une même fonction dit ce qui le couvre : un arbre pousse là où le sol est peint en bois, et ne
// flotte pas. Les grilles viennent de `SolDeCarte` ; les notes et les seuils du couvert sont ceux de `CouvertDeCarte`, qui
// partage la terre de chaque lieu comme le monde la sert. Une place se dit en km de la carte, x vers l'est et y vers le nord.
#ifndef FORGE_TERRE
#define FORGE_TERRE
#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
#include "Packages/com.unity.render-pipelines.core/ShaderLibrary/GlobalSamplers.hlsl"

Texture2D<float> _TerreRelief;       // l'altitude, et ses niveaux de plus en plus larges
Texture2D<float> _TerreOmbres;       // l'ombre que le relief porte sur lui-même
Texture2D<float4> _TerreBruit;       // quatre hasards qui se répètent sans couture
Texture2D<float2> _TerreLoin;        // la mer loin des terres, puis la distance au plus proche bourg
Texture2D<float4> _TerreSeuils;      // les seuils du couvert : sec, écart, herbe, bois
Texture2D<float> _TerreSeuilDeRoche; // le cinquième
Texture2DArray<float> _TerreClimat;  // la température de chaque jour servi au niveau de la mer, sa moyenne, la pluie, le plus chaud de ces jours
Texture2D<float> _TerreProches;      // le morceau de cours d'eau le plus proche
Texture2D<float2> _TerreRives;       // la rive du plus proche lac, puis la distance à l'eau douce
Texture2D<float> _TerreLieux;        // le numéro du lieu de chaque texel ; 0 en mer
Texture2D<float> _TerreFrontieres;   // la distance à la plus proche frontière
StructuredBuffer<float4> _TerreBourgs; // par numéro de lieu : le centre de son bourg, son rayon en km, 0 sans bourg, et sa façon de bâtir
StructuredBuffer<float4> _TerrePoints; // les points des cours : x, y, demi-largeur, et si un morceau en part
float4 _TerreCadre;    // le coin sud-ouest des grilles, puis l'inverse de leur largeur et de leur hauteur, en km
float4 _TerreGrilles;  // la largeur et la hauteur de la grille des lieux, en texels, puis leur pas en km
float4 _TerreRecoin;   // le coin sud-ouest du relief, l'inverse de son pas en km, et les mètres d'un texel plein
float4 _TerreTaille;   // la largeur et la hauteur du relief, puis leurs inverses
float4 _TerreDate;     // les deux couches de température qui encadrent le jour, la part de la seconde, et le jour de l'année
float4 _TerreEtat;     // le couvert est-il servi, les eaux le sont-elles, la couche de la moyenne, celle de la pluie
float4 _TerreGrille;   // la place du premier nœud de la grille du sol, son pas, et le glissement de ses nœuds impairs
float4 _TerreBourg;    // l'échelle des bourgs dans cette vue, et ce qu'il en reste quand elle s'éloigne
float _TerreSeule; // 1 : la terre sans rien de ce que l'écran y trace
float4 _TerreCercles[2]; // le lieu choisi, puis celui que la souris désigne : leur centre, le rayon de leur cercle en km, et 1 pour les montrer
float4 _TerreVue;      // les km d'un pixel, la demi-hauteur de la vue en km, les km dessinés d'un mètre d'altitude, la part des teintes

// Une couleur donnée comme à l'écran, de 0 à 255, rendue en lumière.
#define TEINTE(r, g, b) (float3(pow((r) / 255.0, 2.2), pow((g) / 255.0, 2.2), pow((b) / 255.0, 2.2)))

// ---------- Le hasard ----------
float Hasard(float2 p)
{
    uint2 q = (uint2)(int2)floor(p); uint h = q.x * 0x9E3779B1u ^ q.y * 0x85EBCA77u;
    h ^= h >> 15; h *= 0x2C1B3C6Du; h ^= h >> 12; h *= 0x297A2D39u; h ^= h >> 15;
    return (h & 0xFFFFFFu) / 16777216.0;
}
float2 Hasard2(float2 p) { return float2(Hasard(p), Hasard(p + 71.7)); }
// Un hasard qui se répète tous les `tour` km ; de loin, il s'éteint dans sa moyenne.
float4 Bruit(float2 km, float tour) { return _TerreBruit.Sample(sampler_TrilinearRepeat, km / tour); }
float4 BruitA(float2 km, float tour, float niveau) { return _TerreBruit.SampleLevel(sampler_TrilinearRepeat, km / tour, niveau); }

// ---------- Le relief ----------
// L'altitude en mètres entre seize cases, et sa pente en mètres par mètre : la surface même de `ReliefDeCarte.Altitude`.
float ReliefDePres(float2 km, out float2 pente)
{
    float2 p = (km - _TerreRecoin.xy) * _TerreRecoin.z - 0.5, b = floor(p), t = p - b, s = 1.0 - t;
    float4 wx = float4(s.x * s.x * s.x, 4.0 - 6.0 * t.x * t.x + 3.0 * t.x * t.x * t.x, 4.0 - 6.0 * s.x * s.x + 3.0 * s.x * s.x * s.x, t.x * t.x * t.x) / 6.0;
    float4 wy = float4(s.y * s.y * s.y, 4.0 - 6.0 * t.y * t.y + 3.0 * t.y * t.y * t.y, 4.0 - 6.0 * s.y * s.y + 3.0 * s.y * s.y * s.y, t.y * t.y * t.y) / 6.0;
    float4 dx = float4(-s.x * s.x, 3.0 * t.x * t.x - 4.0 * t.x, 4.0 * s.x - 3.0 * s.x * s.x, t.x * t.x) * 0.5;
    float4 dy = float4(-s.y * s.y, 3.0 * t.y * t.y - 4.0 * t.y, 4.0 * s.y - 3.0 * s.y * s.y, t.y * t.y) * 0.5;
    float4 so = _TerreRelief.Gather(sampler_PointClamp, b * _TerreTaille.zw), se = _TerreRelief.Gather(sampler_PointClamp, (b + float2(2, 0)) * _TerreTaille.zw);
    float4 no = _TerreRelief.Gather(sampler_PointClamp, (b + float2(0, 2)) * _TerreTaille.zw), ne = _TerreRelief.Gather(sampler_PointClamp, (b + 2.0) * _TerreTaille.zw);
    float4 l0 = float4(so.w, so.z, se.w, se.z), l1 = float4(so.x, so.y, se.x, se.y), l2 = float4(no.w, no.z, ne.w, ne.z), l3 = float4(no.x, no.y, ne.x, ne.y);
    float4 h = float4(dot(wx, l0), dot(wx, l1), dot(wx, l2), dot(wx, l3)), e = float4(dot(dx, l0), dot(dx, l1), dot(dx, l2), dot(dx, l3));
    pente = float2(dot(wy, e), dot(dy, h)) * _TerreRecoin.w * _TerreRecoin.z * 0.001;
    return dot(wy, h) * _TerreRecoin.w;
}
float2 VersLeRelief(float2 km) { return (km - _TerreRecoin.xy) * _TerreRecoin.z * _TerreTaille.zw; }
float AltitudeDeLoin(float2 uv, float niveau) { return _TerreRelief.SampleLevel(sampler_TrilinearClamp, uv, niveau) * _TerreRecoin.w; }
float ReliefDeLoin(float2 km, float niveau, out float2 pente)
{
    float2 uv = VersLeRelief(km); float cases = exp2(niveau); float2 e = cases * _TerreTaille.zw;
    pente = float2(AltitudeDeLoin(uv + float2(e.x, 0), niveau) - AltitudeDeLoin(uv - float2(e.x, 0), niveau), AltitudeDeLoin(uv + float2(0, e.y), niveau) - AltitudeDeLoin(uv - float2(0, e.y), niveau)) * _TerreRecoin.z * 0.001 / (2.0 * cases);
    return AltitudeDeLoin(uv, niveau);
}
// Le relief qu'un pixel de tant de km peut montrer : fin de près, lissé de loin.
float Relief(float2 km, float kmParPixel, out float2 pente)
{
    float niveau = log2(max(kmParPixel * _TerreRecoin.z, 1e-3)), loin = saturate(niveau + 0.5); float h = 0; pente = 0;
    if (loin < 1.0) h = ReliefDePres(km, pente);
    if (loin > 0.0) { float2 autre; float hl = ReliefDeLoin(km, max(niveau, 0.0), autre); h = lerp(h, hl, loin); pente = lerp(pente, autre, loin); }
    return h;
}
// La hauteur du sol dessiné, en km, sous une place : la même pour le sol et pour ce qui s'y pose.
float HauteurDuSol(float2 km) { float2 pente; return ReliefDePres(km, pente) * _TerreVue.z; }

// Les sillons que l'eau creuse dans un versant, que le relief d'un kilomètre ne montre pas : dans chaque case, une vague courte couchée
// dans le sens de la pente, à un pas tiré au sort. Rend leur hauteur et leur pente, pour une amplitude de 1 et des cases d'un km.
float3 Sillons(float2 p, float2 travers, float ondes)
{
    float2 i = floor(p), f = p - i; float haut = 0, poids = 1e-3; float2 pente = 0;
    for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++)
    {
        float2 c = i + float2(a, b), r = f - float2(a, b) - Hasard2(c + 13.0) * 0.8 - 0.1; float g = exp(-3.2 * dot(r, r)), phase = dot(r, travers) * ondes + 6.2832 * Hasard(c + 37.0);
        haut += g * cos(phase); pente -= g * sin(phase) * ondes * travers; poids += g;
    }
    return float3(haut, pente) / poids;
}

// ---------- Le climat ----------
float2 VersLeCadre(float2 km) { return (km - _TerreCadre.xy) * _TerreCadre.zw; }
float Climat(float2 uv, float couche) { return _TerreClimat.SampleLevel(sampler_LinearClamp, float3(uv, couche), 0); }
static const float DEGRES_PAR_METRE = 0.0065;
// La température d'une place à cette altitude : celle du jour, puis la moyenne de l'année ; et sa pluie d'une année, en mètres.
float3 Temps(float2 uv, float h)
{
    float jour = lerp(Climat(uv, _TerreDate.x), Climat(uv, _TerreDate.y), _TerreDate.z);
    return float3(jour - DEGRES_PAR_METRE * h, Climat(uv, _TerreEtat.z) - DEGRES_PAR_METRE * h, Climat(uv, _TerreEtat.w));
}

// La température du mois le plus chaud à cette altitude ; aucun arbre ne tient où elle reste sous `ETE_DES_ARBRES`.
float Ete(float2 uv, float h) { return Climat(uv, _TerreEtat.w + 1.0) - DEGRES_PAR_METRE * h; }
static const float ETE_DES_ARBRES = 9.0;

// ---------- Ce qui couvre la terre ----------
static const float PORTEE_DU_BOURG_KM = 24.0, PORTEE_DE_L_EAU_KM = 12.0, PORTEE_DE_LA_RIVE_KM = 3.0;
struct Notes { float sec, ecart, herbe, nu; };
// Les quatre notes d'une place, comme `CouvertDeCarte.Noter`. `longs` et `courts` : les deux hasards lus à cette place.
Notes Noter(float h, float pente, float pluie, float ete, float bourgKm, float eauKm, float4 longs, float4 courts)
{
    Notes n; float aride = 1.0 - saturate((pluie - 0.15) / 0.35);
    n.sec = 0.5 * saturate(pente / 0.02) + 0.3 * saturate(eauKm / 5.0) + 0.15 * saturate(h / 200.0) + 0.45 * lerp(courts.a, longs.a, 0.5);
    n.ecart = 0.42 * saturate(pente / 0.25) + 0.22 * saturate(h / 2200.0) + 0.16 * saturate(bourgKm / 18.0) + (0.08 + 0.82 * aride) * saturate(eauKm / 6.0) + 0.3 * lerp(courts.r, longs.r, 0.55);
    n.herbe = 0.35 * saturate(pente / 0.15) + 0.25 * saturate(bourgKm / 14.0) + 0.25 * (1.0 - saturate(eauKm / 2.5)) + 0.45 * lerp(courts.g, longs.g, 0.35);
    n.nu = 0.7 * saturate(h / 3000.0) + 0.3 * saturate(pente / 0.7) + 0.6 * saturate((10.5 - ete) / 4.0) + 0.2 * lerp(courts.b, longs.b, 0.5);
    return n;
}
// Les notes d'une place et les trois hasards qui les font, tels qu'un pixel de tant de km peut les montrer. Le plus fin dentelle le bord
// d'un bois ou d'un champ sous le kilomètre ; de loin, les plus courts s'éteignent avant que leur répétition ne se voie.
struct Place { Notes notes; float4 longs, courts, fins; };
float NiveauDuBruit(float tour, float kmParPixel) { return max(log2(max(kmParPixel, 1e-4) / tour * 512.0), 0.0); }
Place NoterIci(float2 km, float2 uv, float h, float raide, float pluie, float eauKm, float kmParPixel)
{
    Place p; float4 moyen = 0.5;
    p.longs = BruitA(km, 97.0, NiveauDuBruit(97.0, kmParPixel)); p.courts = lerp(BruitA(km, 23.0, NiveauDuBruit(23.0, kmParPixel)), moyen, smoothstep(0.7, 1.6, kmParPixel));
    p.fins = lerp(BruitA(km + 5.3, 3.7, NiveauDuBruit(3.7, kmParPixel)), moyen, smoothstep(0.35, 0.8, kmParPixel));
    p.notes = Noter(h, raide, pluie, Ete(uv, h), PORTEE_DU_BOURG_KM * _TerreLoin.SampleLevel(sampler_LinearClamp, uv, 0).y, eauKm, p.longs, p.courts);
    p.notes.sec += 0.06 * (p.fins.a - 0.5); p.notes.ecart += 0.05 * (p.fins.r - 0.5); p.notes.herbe += 0.08 * (p.fins.g - 0.5); p.notes.nu += 0.10 * (p.fins.b - 0.5) + 0.05 * (p.courts.a - 0.5);
    return p;
}
struct Seuils { float sec, ecart, herbe, bois, landes; };
Seuils LireLesSeuils(float2 uv)
{
    float4 quatre = _TerreSeuils.SampleLevel(sampler_LinearClamp, uv, 0) * 3.0 - 0.5; Seuils s;
    s.sec = quatre.x; s.ecart = quatre.y; s.herbe = quatre.z; s.bois = quatre.w; s.landes = _TerreSeuilDeRoche.SampleLevel(sampler_LinearClamp, uv, 0) * 3.0 - 0.5;
    return s;
}
// La part de chaque couvert, dont la somme est 1 : `flou`, la demi-largeur du passage de l'un à l'autre, en notes.
struct Couvert { float champs, pres, bois, landes, marais, roche; };
float Passe(float note, float seuil, float flou) { return smoothstep(seuil - flou, seuil + flou, note); }
Couvert Partager(Notes n, Seuils s, float4 flou)
{
    float sec = Passe(n.sec, s.sec, flou.x), ecart = Passe(n.ecart, s.ecart, flou.y), herbe = Passe(n.herbe, s.herbe, flou.z), nu = Passe(n.nu, s.bois, flou.w), roche = Passe(n.nu, s.landes, flou.w);
    Couvert c; c.marais = 1.0 - sec; c.champs = sec * (1.0 - ecart) * (1.0 - herbe); c.pres = sec * (1.0 - ecart) * herbe;
    c.bois = sec * ecart * (1.0 - nu); c.roche = sec * ecart * nu * roche; c.landes = sec * ecart * nu * (1.0 - roche);
    return c;
}

// ---------- Les bourgs ----------
// La distance d'une place au centre du bourg de ce lieu, en rayons du bourg tel que la vue le dessine ; très loin sans bourg.
float AuBourg(float2 km, uint numero) { float4 b = _TerreBourgs[numero]; return b.z > 0.0 && _TerreBourg.y > 0.0 ? length(km - b.xy) / (b.z * _TerreBourg.x * max(_TerreBourg.y, 0.05)) : 1e3; }
// La distance en km d'une place à la plus proche frontière ; sa portée, au loin.
static const float PORTEE_DES_FRONTIERES_KM = 16.0;
float ALaFrontiere(float2 uv) { float v = _TerreFrontieres.SampleLevel(sampler_LinearClamp, uv, 0); return PORTEE_DES_FRONTIERES_KM * v * v; }
uint LieuDe(float2 uv) { return (uint)round(_TerreLieux.Load(int3(clamp(uv, 0.0, 0.99999) * _TerreGrilles.xy, 0)) * 65535.0); }

// ---------- Les eaux ----------
// La distance en km d'une place au bord du plus proche cours d'eau, négative dedans, et sa demi-largeur. `mini` : la plus petite
// demi-largeur dessinée.
float AuCours(float2 km, float mini, out float demi)
{
    float2 p = VersLeCadre(km) * _TerreGrilles.xy - 0.5; int2 b = int2(floor(p)), dernier = int2(_TerreGrilles.xy) - 1; float proche = 1e3; demi = 0; uint avant = 0;
    for (int k = 0; k < 4; k++)
    {
        uint n = (uint)round(_TerreProches.Load(int3(clamp(b + int2(k & 1, k >> 1), 0, dernier), 0)) * 65535.0);
        if (n == 0 || n == avant) continue;
        avant = n;
        for (int v = -1; v <= 1; v++)
        {
            int i = (int)n - 1 + v; if (i < 0) continue;
            float4 a = _TerrePoints[i]; if (a.w < 0.5) continue;
            float4 c = _TerrePoints[i + 1]; float2 d = c.xy - a.xy, r = km - a.xy; float t = saturate(dot(r, d) / max(dot(d, d), 1e-9)), w = max(lerp(a.z, c.z, t), mini), e = length(r - t * d) - w;
            if (e < proche) { proche = e; demi = lerp(a.z, c.z, t); }
        }
    }
    return proche;
}
// La distance à la rive du plus proche lac, en km, négative dans l'eau ; puis la distance à la plus proche eau douce.
float2 AuxRives(float2 uv)
{
    float2 r = _TerreRives.SampleLevel(sampler_LinearClamp, uv, 0);
    return float2(-(r.x * 255.0 - 128.0) / 127.0 * PORTEE_DE_LA_RIVE_KM, PORTEE_DE_L_EAU_KM * r.y * r.y);
}

// ---------- Ce que l'écran trace sur la terre ----------
Texture2D<float4> _TerreTeintes; // par numéro de lieu, la teinte que l'interface lui donne ; son opacité dit un éclat
Texture2D<float> _TerreMarque;   // la distance au bord de la cellule choisie
float4 _TerreChoisis;  // les numéros des lieux de la cellule choisie, du premier au dernier, puis ceux de la cellule survolée
float4 _TerreTraits;   // la portée de la marque en km, la largeur de la table des teintes, et 1 si la bande des pays se montre
// Le liseré d'un pays s'efface sur dix-huit pixels, entre deux km et demi et quatorze. De près, c'est un lavis : la terre y garde ses clairs
// et ses sombres, sur la luminance d'une terre ordinaire.
static const float LISERE_PX = 18.0, LISERE_MIN_KM = 2.5, LISERE_MAX_KM = 14.0, LAVIS = 0.72, TERRE_ORDINAIRE = 0.135;
// Le trait de la marque : sa demi-largeur en km, tenue entre deux demi-largeurs en pixels, et le bord d'encre qui l'entoure.
static const float MARQUE_KM = 0.35, MARQUE_PX = 1.8, MARQUE_MAX_PX = 3.5, BORD_DE_LA_MARQUE_PX = 1.4;
// Ce qu'une teinte couvre de la terre quand elle la couvre ; et ce qu'un éclat en couvre de loin, où il se pose sur des teintes. De près,
// il ne fait que laver la terre nue : elle se lit dessous.
static const float COUVRE = 0.74, COUVRE_D_ECLAT = 0.66, LAVE_D_ECLAT = 0.34;
// La clarté que prend une cellule sous la souris, une cellule marquée ; et ce qu'elle ajoute à la lumière d'une terre nue.
static const float CLARTE_DU_SURVOL = 0.17, CLARTE_DE_LA_MARQUE = 0.12, ECLAIRCIE = 1.7;
float ALaMarque(float2 uv) { float v = _TerreMarque.SampleLevel(sampler_LinearClamp, uv, 0); return _TerreTraits.x * v * v; }
float4 TeinteDuLieu(uint numero) { uint l = max((uint)_TerreTraits.y, 1u); return _TerreTeintes.Load(int3(numero % l, numero / l, 0)); }
float LargeurDuLisere(float kmParPixel) { return clamp(LISERE_PX * kmParPixel, LISERE_MIN_KM, LISERE_MAX_KM); }
float Parmi(float numero, float2 bornes) { return bornes.x > 0.0 && numero >= bornes.x && numero <= bornes.y ? 1.0 : 0.0; }
float3 Laver(float3 teinte, float3 dessous) { return teinte * clamp(dot(dessous, float3(0.3, 0.59, 0.11)) / TERRE_ORDINAIRE, 0.35, 2.0) * 0.9; }

// ---------- Les matières de Chambéry ----------
Texture2DArray<float4> _TerreMatieres, _TerreMatieresRelief; // la couleur et la hauteur ; la normale, la rugosité, l'occlusion
float4 _TerreCouches[9];  // pour chaque matière, l'inverse de sa couleur moyenne, puis sa couche
float _TerreDecor;        // 1 quand les matières sont là
static const int LABOUR = 0, HERBE_SECHE = 1, PRE = 2, SOUS_BOIS = 3, FALAISE = 4, ROCHER = 5, GRAVIER = 6, BOUE = 7, NEIGE = 8;
// Le grain d'une matière, 1 en moyenne : sa couleur rapportée à sa moyenne, lue à deux tailles tournées l'une contre l'autre, qui ne se
// répètent jamais ensemble. `tour` : le côté, en km, qu'on donne au carreau sur la carte. Un carreau de peu de pixels se lirait comme un
// damier : le grain s'éteint avant.
static const float CARREAU_MIN_PX = 34.0, CARREAU_PLEIN_PX = 105.0;
float3 Grain(int m, float2 km, float tour, float kmParPixel)
{
    float force = _TerreDecor * smoothstep(CARREAU_MIN_PX, CARREAU_PLEIN_PX, tour / max(kmParPixel, 1e-4)); if (force <= 0.0) return float3(1, 1, 1);
    float4 c = _TerreCouches[m]; float n = max(log2(max(kmParPixel, 1e-4) / tour * 1024.0), 0.0); float2 autre = float2(0.83 * km.x - 0.56 * km.y, 0.56 * km.x + 0.83 * km.y) / (tour * 3.1);
    float3 g = 0.55 * _TerreMatieres.SampleLevel(sampler_TrilinearRepeat, float3(km / tour, c.w), n).rgb + 0.45 * _TerreMatieres.SampleLevel(sampler_TrilinearRepeat, float3(autre, c.w), max(n - 1.63, 0.0)).rgb;
    return lerp(float3(1, 1, 1), g * c.rgb, force);
}
// La pente que sa normale ajoute au sol.
float2 Rides(int m, float2 km, float tour, float kmParPixel)
{
    float n = max(log2(max(kmParPixel, 1e-4) / tour * 1024.0), 0.0); float2 r = _TerreMatieresRelief.SampleLevel(sampler_TrilinearRepeat, float3(km / tour, _TerreCouches[m].w), n).xy * 2.0 - 1.0;
    return -r * _TerreDecor;
}

// ---------- La lumière ----------
// Du nord-ouest, à mi-hauteur ; un peu chaude au soleil, un peu froide à l'ombre. 1 sur un sol plat au soleil.
static const float3 LUMIERE = float3(-0.5145, 0.686, 0.5145), CHAUDE = float3(1.06, 1.0, 0.91), FROIDE = float3(0.86, 0.95, 1.10);
float3 Lumiere(float3 normale, float auSoleil)
{
    float direct = saturate(dot(normale, LUMIERE)) / LUMIERE.y * auSoleil, ciel = 0.5 + 0.5 * normale.y;
    return 0.74 * direct * CHAUDE + 0.28 * ciel * FROIDE;
}
#endif
