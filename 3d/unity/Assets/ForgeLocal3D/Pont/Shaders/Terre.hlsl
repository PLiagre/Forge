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
Texture2D<float> _TerreFermees;      // la part d'eau fermée, un lac ou une mer que la terre enferme, et ses niveaux de plus en plus larges
Texture2D<float> _TerreLieux;        // le numéro du lieu de chaque texel ; 0 en mer
Texture2D<float> _TerreFrontieres;   // la distance à la plus proche frontière
Texture2D<float> _TerreEstompe;      // la proximité à une coupe de la carte, 1 sur elle et au-delà
StructuredBuffer<float4> _TerreBourgs; // par numéro de lieu : le centre de son bourg, son rayon en km, 0 sans bourg, et sa façon de bâtir
StructuredBuffer<float4> _TerreButtes; // par numéro de lieu : le milieu de la butte de son château autour de ce centre, son rayon, 0 sans château ; puis jusqu'où vont ses maisons et ses murs
StructuredBuffer<float4> _TerrePoints; // les points des cours : x, y, demi-largeur, et si un morceau en part
float4 _TerreCadre;    // le coin sud-ouest des grilles, puis l'inverse de leur largeur et de leur hauteur, en km
float4 _TerreGrilles;  // la largeur et la hauteur de la grille des lieux, en texels, puis leur pas en km
float4 _TerreRecoin;   // le coin sud-ouest du relief, l'inverse de son pas en km, et les mètres d'un texel plein
float4 _TerreTaille;   // la largeur et la hauteur du relief, puis leurs inverses
float4 _TerreDate;     // les deux couches de température qui encadrent le jour, la part de la seconde, et le jour de l'année
float4 _TerreEtat;     // le couvert est-il servi, les eaux le sont-elles, la couche de la moyenne, celle de la pluie
float4 _TerreGrille;   // la place du premier nœud de la grille du sol, son pas, et le glissement de ses nœuds impairs
float4 _TerreBourg;    // l'échelle des bourgs dans cette vue, ce qu'il en reste quand elle s'éloigne, et de combien leurs maisons y sont grossies
float _TerreSeule; // 1 : la terre sans rien de ce que l'écran y trace
float4 _TerreLumiere;  // d'où vient la lumière
float4 _TerrePortee;   // l'image des ombres portées (`OmbresDeCarte`) : son coin et l'inverse de son côté en km, et l'inverse de la plus grande hauteur
float4 _TerreOmbree;   // le côté d'un de ses texels en km, la force de ces ombres dans cette vue, le nombre de ses texels et son inverse
float4 _TerreCercles[2]; // le lieu choisi, puis celui que la souris désigne : leur centre, le rayon de leur cercle en km, et 1 pour les montrer
float4 _TerreVue;      // les km d'un pixel, la demi-hauteur de la vue en km, les km dessinés d'un mètre d'altitude, la part des teintes
float4 _TerreFeuille;  // ce que la feuille de papier a pris de la terre dans cette vue, de 0 à 1
float4 _TerrePapier, _TerreEncre; // le papier de cette feuille, et l'encre de ses dessins

// Le rayon où se trace le cercle d'un lieu : autour de son bourg, à l'échelle où il se dessine, et jamais sous tant de pixels.
static const float CERCLE_MIN_PX = 11.0;
float RayonDuCercle(float4 cercle, float kmParPixel) { return max(cercle.z * _TerreBourg.x * max(_TerreBourg.y, 0.05), CERCLE_MIN_PX * kmParPixel); }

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

// Les ravins et les arêtes d'un versant : trois ou quatre tailles de sillons, chacune couchée dans la pente que la précédente a laissée. Une
// taille ne paraît que si elle couvre assez de pixels. Rend la hauteur ajoutée, en mètres, la pente ajoutée, et de -1 au fond d'un
// ravin à 1 sur une arête, vive entre des creux ronds. `force` : ce qu'il en reste ici ; `tailles` : combien on en lit.
static const float RAVIN_KM = 2.7, RAVIN_SUIVANT = 0.46, ONDES_D_UN_RAVIN = 6.6, CREUX_D_UN_RAVIN = 0.82, RAIDE_MAX = 0.80;
float4 Ravines(float2 km, float2 pente, float force, int tailles, float kmParPixel)
{
    float raide = length(pente); force *= saturate((raide - 0.035) / 0.12); if (force <= 0.0) return 0.0;
    float haut = 0.0, arete = 0.0, cote = RAVIN_KM; float2 s = pente;
    [loop] for (int k = 0; k < tailles; k++, cote *= RAVIN_SUIVANT)
    {
        float vue = force * smoothstep(3.0, 9.0, cote / kmParPixel); if (vue <= 0.0) break;
        float l = max(length(s), 1e-4), a = CREUX_D_UN_RAVIN * min(l, RAIDE_MAX); float3 r = Sillons(km / cote + 17.3 * k, float2(-s.y, s.x) / l, ONDES_D_UN_RAVIN); float vif = sqrt(max(2.0 - 2.0 * r.x, 0.0) + 0.05), forme = 1.35 - vif;
        haut += vue * a * cote / ONDES_D_UN_RAVIN * 1000.0 * forme; s += vue * a / (ONDES_D_UN_RAVIN * vif) * r.yz; arete += vue * forme * (k == 0 ? 0.55 : k == 1 ? 0.3 : 0.15);
    }
    return float4(haut, s - pente, arete);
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

// Ce qu'un bois du midi a de clair, de 0 à 1 : sous un ciel chaud et sec, les arbres s'écartent et l'herbe paraît entre eux.
float Clairiere(float3 temps) { return saturate((temps.y - 11.6) / 2.4) * saturate((0.95 - temps.z) / 0.35); }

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
// Ce que deux bruits montrent à la taille de quelques pixels, et rien de plus large : autour de 0.
float2 Fines(float2 km, float tour, float kmParPixel) { float n = NiveauDuBruit(tour, kmParPixel) + 1.2; return BruitA(km, tour, n).bg - BruitA(km, tour, n + 2.2).bg; }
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

// La distance à la rive du plus proche lac, en km, négative dans l'eau ; puis la distance à la plus proche eau douce.
float2 AuxRives(float2 uv)
{
    float2 r = _TerreRives.SampleLevel(sampler_LinearClamp, uv, 0);
    return float2(-(r.x * 255.0 - 128.0) / 127.0 * PORTEE_DE_LA_RIVE_KM, PORTEE_DE_L_EAU_KM * r.y * r.y);
}

// ---------- Les bourgs ----------
// La distance d'une place au centre du bourg de ce lieu, en rayons du bourg tel que la vue le dessine ; très loin sans bourg.
float AuBourg(float2 km, uint numero) { float4 b = _TerreBourgs[numero]; return b.z > 0.0 && _TerreBourg.y > 0.0 ? length(km - b.xy) / (b.z * _TerreBourg.x * max(_TerreBourg.y, 0.05)) : 1e3; }
// La distance en km d'une place à la plus proche frontière ; sa portée, au loin.
static const float PORTEE_DES_FRONTIERES_KM = 16.0;
float ALaFrontiere(float2 uv) { float v = _TerreFrontieres.SampleLevel(sampler_LinearClamp, uv, 0); return PORTEE_DES_FRONTIERES_KM * v * v; }
uint LieuDe(float2 uv) { return (uint)round(_TerreLieux.Load(int3(clamp(uv, 0.0, 0.99999) * _TerreGrilles.xy, 0)) * 65535.0); }

// ---------- Le sol dessiné ----------
// Un château se dresse sur une butte : le sol s'y aplanit, un peu plus haut que ce qu'il y a dessous, et ses pentes rejoignent le terrain.
static const float HAUTEUR_D_UNE_BUTTE_M = 42.0, PIED_D_UNE_BUTTE = 1.7;
void LeverLaButte(float2 km, inout float h, inout float2 pente)
{
    if (_TerreBourg.y <= 0.0) return;
    uint n = LieuDe(VersLeCadre(km)); float4 b = _TerreButtes[n]; if (b.z <= 0.0) return;
    float s = _TerreBourg.x, r = s * b.z; float2 o = _TerreBourgs[n].xy + s * b.xy, v = km - o; float d = length(v); if (d >= PIED_D_UNE_BUTTE * r) return;
    float2 autre; float plat = ReliefDePres(o, autre) + HAUTEUR_D_UNE_BUTTE_M * s, t = saturate((PIED_D_UNE_BUTTE - d / r) / (PIED_D_UNE_BUTTE - 1.0)), part = t * t * (3.0 - 2.0 * t) * _TerreBourg.y;
    pente = pente * (1.0 - part) - (plat - h) * 0.001 * 6.0 * t * (1.0 - t) / ((PIED_D_UNE_BUTTE - 1.0) * r) * _TerreBourg.y * v / max(d, 1e-4); h = lerp(h, plat, part);
}
// Ce que les ravins gardent de leur force à une place : rien au bord de l'eau ni dans un bourg, dont le sol est aplani.
float ForceDesRavins(float2 km, float2 uv)
{
    float r = _TerreRives.SampleLevel(sampler_LinearClamp, uv, 0).y, eau = PORTEE_DE_L_EAU_KM * r * r;
    return saturate((eau - 0.10) / 1.1) * smoothstep(0.85, 1.7, AuBourg(km, LieuDe(uv)));
}
// Le relief qu'un pixel de tant de km peut montrer : raviné de près, lissé de loin. `arete` : de -1 au fond d'un ravin à 1 sur une arête.
float Relief(float2 km, float kmParPixel, out float2 pente, out float arete)
{
    float niveau = log2(max(kmParPixel * _TerreRecoin.z, 1e-3)), loin = saturate(niveau + 0.5); float h = 0; pente = 0; arete = 0;
    if (loin < 1.0) { h = ReliefDePres(km, pente); float4 r = Ravines(km, pente, ForceDesRavins(km, VersLeCadre(km)), 4, kmParPixel); h += r.x; pente += r.yz; arete = r.w; LeverLaButte(km, h, pente); }
    if (loin > 0.0) { float2 autre; float hl = ReliefDeLoin(km, max(niveau, 0.0), autre); h = lerp(h, hl, loin); pente = lerp(pente, autre, loin); arete *= 1.0 - loin; }
    return h;
}
// L'altitude du sol dessiné sous une place, en mètres : la même pour le sol et pour ce qui s'y pose.
float AltitudeDuSol(float2 km) { float2 pente; float h = ReliefDePres(km, pente); h += Ravines(km, pente, ForceDesRavins(km, VersLeCadre(km)), 3, _TerreVue.x).x; LeverLaButte(km, h, pente); return h; }
float HauteurDuSol(float2 km) { return AltitudeDuSol(km) * _TerreVue.z; }

// ---------- Le parcellaire ----------
// Les terres d'un finage : des quartiers aux bords droits, chacun labouré dans son sens et coupé en longues lanières. Un lopin est un bout
// de lanière ; il est tout entier en champ, en pré ou en friche, le plus souvent comme son quartier. Entre deux quartiers, une haie ou un chemin.
static const float QUARTIER_KM = 2.3, LANIERE_KM = 0.19, LOPIN_KM = 1.15;
struct Parcelle { float2 centre, milieu, sens, versLeBord; float cle, hasard, auLong, enTravers, large, longue, auBord, haie; };
Parcelle Parceller(float2 ici_)
{
    // Aucun bord n'est tout à fait droit : la terre se plie un peu sous le découpage.
    float2 plie = 0.9 * (BruitA(ici_, 31.0, 5.0).rg - 0.5), km = ici_ + plie;
    Parcelle p; float2 q = km / QUARTIER_KM, b = floor(q), sites[9], cases[9]; float proche = 1e9; int ici = 0, k;
    [unroll] for (k = 0; k < 9; k++) { cases[k] = b + float2(k % 3 - 1, k / 3 - 1); sites[k] = cases[k] + 0.5 + 0.76 * (Hasard2(cases[k] + 411.5) - 0.5); float2 d = q - sites[k]; float dd = dot(d, d); if (dd < proche) { proche = dd; ici = k; } }
    float2 m = sites[ici], cellule = cases[ici], autre = cellule; p.auBord = 1e9; p.versLeBord = float2(1, 0);
    [unroll] for (k = 0; k < 9; k++) { float2 d = sites[k] - m; float l = length(d), e = 0.5 * l - dot(q - m, d / max(l, 1e-4)); if (l > 1e-4 && e < p.auBord) { p.auBord = e; p.versLeBord = d / l; autre = cases[k]; } }
    p.auBord *= QUARTIER_KM; float2 paire = cellule + autre, ecart = abs(cellule - autre); p.haie = Hasard(float2(paire.x + 57.0 * ecart.x, paire.y + 31.0 * ecart.y) + 0.5);
    float angle = 3.1416 * Hasard(cellule + 0.5), co, si; sincos(angle, si, co); float2 r = km - m * QUARTIER_KM; r = float2(co * r.x + si * r.y, co * r.y - si * r.x);
    float courbe = 0.06 * sin(1.7 * r.x + 6.2832 * Hasard(cellule + 3.5)); r.y += courbe; p.cle = cellule.x * 17.0 + cellule.y * 131.0; p.large = LANIERE_KM * lerp(0.8, 1.55, Hasard(cellule + 9.5));
    float rang = floor(r.y / p.large), h = Hasard(float2(rang, p.cle) + 0.5), lng = LOPIN_KM * lerp(0.75, 1.4, h), x = r.x / lng + 7.0 * h, bout = floor(x); p.enTravers = r.y / p.large - rang; p.auLong = x - bout; p.longue = lng;
    float2 mi = float2((bout + 0.5 - 7.0 * h) * lng, (rang + 0.5) * p.large - courbe); p.milieu = m * QUARTIER_KM + float2(co * mi.x - si * mi.y, si * mi.x + co * mi.y) - plie; p.centre = m * QUARTIER_KM - plie; p.sens = float2(co, si); p.hasard = Hasard(float2(13.0 * bout + rang, p.cle) + 5.5); return p;
}
// Ce qui couvre une place, tel que le sol le peint et que les arbres le lisent : les parts du lieu, où un lopin entier est en champ ou n'y est pas.
// `finesse` et `quartiers` : de près, 1 ; de loin, 0, où les lopins, puis les quartiers, se fondent.
struct SolIci { Couvert couvert; Parcelle parcelle; float finesse, quartiers; };
static const float LOPINS_PRES_KM = 0.075, LOPINS_LOIN_KM = 0.17, QUARTIERS_PRES_KM = 0.22, QUARTIERS_LOIN_KM = 0.5, LOIN_DES_CHAMPS = 0.16;
SolIci Couvrir(float2 km, float2 uv, Place place, float pluie, float eauKm, float kmParPixel, float4 flou)
{
    SolIci s; Seuils t = LireLesSeuils(uv); s.couvert = Partager(place.notes, t, flou); s.parcelle = (Parcelle)0; s.finesse = 0.0; s.quartiers = 1.0 - smoothstep(QUARTIERS_PRES_KM, QUARTIERS_LOIN_KM, kmParPixel);
    if (place.notes.ecart - t.ecart > LOIN_DES_CHAMPS || t.ecart < -0.4) s.quartiers = 0.0;
    if (s.quartiers > 0.0)
    {
        float fin = 1.0 - smoothstep(LOPINS_PRES_KM, LOPINS_LOIN_KM, kmParPixel); s.parcelle = Parceller(km); s.finesse = fin;
        if (fin > 0.0)
        {
            float2 m = lerp(s.parcelle.centre, s.parcelle.milieu, 0.4), uvm = VersLeCadre(m), pm; float hm = ReliefDePres(m, pm); Notes n = NoterIci(m, uvm, hm, length(pm), pluie, AuxRives(uvm).y, 0.12).notes; Seuils tm = LireLesSeuils(uvm);
            float champ = n.sec > tm.sec && n.ecart < tm.ecart && n.herbe < tm.herbe ? smoothstep(0.08, 0.13, eauKm) : 0.0, libre = 1.0 - champ; Couvert c = s.couvert;
            s.couvert.champs = lerp(c.champs, champ, fin); s.couvert.pres = lerp(c.pres, (c.pres + c.champs) * libre, fin); s.couvert.bois = lerp(c.bois, c.bois * libre, fin); s.couvert.landes = lerp(c.landes, c.landes * libre, fin); s.couvert.marais = lerp(c.marais, c.marais * libre, fin); s.couvert.roche = lerp(c.roche, c.roche * libre, fin);
        }
    }
    return s;
}
// Ce que porte un quartier : 0, les trois soles ; 1, la vigne, où l'année est assez chaude ; 2, des arbres à fruits sur l'herbe, des oliviers au midi.
int Culture(Parcelle p, float3 temps)
{
    float h = Hasard(float2(p.cle, 41.5)), vignes = 0.26 * saturate((temps.y - 9.8) / 3.0) * saturate((temps.z - 0.28) / 0.14); return h < vignes ? 1 : h < vignes + lerp(0.05, 0.20, saturate((temps.y - 12.0) / 1.5)) ? 2 : 0;
}
// La part des bords de quartier plantés d'une haie : beaucoup sous un ciel humide, presque aucun au sec.
float PartDesHaies(float pluie, float moyenne) { return lerp(0.10, 0.66, saturate((pluie - 0.55) / 0.35)) * saturate((moyenne - 2.0) / 3.0); }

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

// ---------- Ce que l'écran trace sur la terre ----------
Texture2D<float4> _TerreTeintes; // par numéro de lieu, la teinte que l'interface lui donne ; son opacité dit un éclat
Texture2D<float> _TerreMarque;   // la distance au bord de la cellule choisie
float4 _TerreChoisis;  // les numéros des lieux de la cellule choisie, du premier au dernier, puis ceux de la cellule survolée
float4 _TerreTraits;   // la portée de la marque en km, la largeur de la table des teintes, et 1 si la bande des pays se montre
// Le liseré d'un pays s'efface sur dix-huit pixels, entre un km et demi et quatorze. De près, c'est un lavis : la terre y garde ses clairs
// et ses sombres, sur la luminance d'une terre ordinaire.
static const float LISERE_PX = 18.0, LISERE_MIN_KM = 1.5, LISERE_MAX_KM = 14.0, TERRE_ORDINAIRE = 0.135;
// Le trait de la marque : sa demi-largeur en km, tenue entre deux demi-largeurs en pixels, et le bord d'encre qui l'entoure.
static const float MARQUE_KM = 0.35, MARQUE_PX = 1.8, MARQUE_MAX_PX = 3.5, BORD_DE_LA_MARQUE_PX = 1.4;
// Ce qu'un éclat couvre de la terre là où il se pose sur des teintes. De près, il ne fait que laver la terre nue : elle se lit dessous.
static const float COUVRE_D_ECLAT = 0.66, LAVE_D_ECLAT = 0.34;
// La clarté que prend une cellule sous la souris, une cellule marquée ; et ce qu'elle ajoute à la lumière d'une terre nue.
static const float CLARTE_DU_SURVOL = 0.17, CLARTE_DE_LA_MARQUE = 0.12, ECLAIRCIE = 1.7;
float ALaMarque(float2 uv) { float v = _TerreMarque.SampleLevel(sampler_LinearClamp, uv, 0); return _TerreTraits.x * v * v; }
float4 TeinteDuLieu(uint numero) { uint l = max((uint)_TerreTraits.y, 1u); return _TerreTeintes.Load(int3(numero % l, numero / l, 0)); }
float LargeurDuLisere(float kmParPixel) { return clamp(LISERE_PX * kmParPixel, LISERE_MIN_KM, LISERE_MAX_KM); }
// Ce que la couleur d'un pays couvre de sa terre, de près, à tant de km de sa frontière : un filet franc contre elle, puis un voile qui se perd.
static const float FILET_PX = 4.6, FILET_MIN_KM = 0.10, FILET_MAX_KM = 3.0, FORCE_DU_FILET = 0.78, FORCE_DU_VOILE = 0.28;
float BandeDuPays(float distance, float kmParPixel)
{
    float filet = clamp(FILET_PX * kmParPixel, FILET_MIN_KM, FILET_MAX_KM), voile = saturate(1.0 - distance / LargeurDuLisere(kmParPixel));
    return max(FORCE_DU_FILET * (1.0 - smoothstep(0.62 * filet, filet, distance)), FORCE_DU_VOILE * voile * sqrt(voile));
}
float Parmi(float numero, float2 bornes) { return bornes.x > 0.0 && numero >= bornes.x && numero <= bornes.y ? 1.0 : 0.0; }
float3 Laver(float3 teinte, float3 dessous) { float3 vive = max(lerp(dot(teinte, float3(0.3, 0.59, 0.11)).xxx, teinte, 1.5), 0.0); return vive * clamp(dot(dessous, float3(0.3, 0.59, 0.11)) / TERRE_ORDINAIRE, 0.35, 1.5) * 0.8; }

// ---------- La feuille de papier ----------
// De loin, la carte est une feuille : un papier, des lavis, des traits de plume (`DessinsDeCarte`). Son grain garde sa taille à l'écran et tient pourtant
// à la carte : deux tailles du même hasard se relaient quand la vue monte. Autour de 0.
float4 GrainDuPapier(float2 km, float kmParPixel)
{
    float n = log2(max(kmParPixel, 1e-4)), k = floor(n), t = n - k, tour = 340.0 * exp2(k);
    return (lerp(BruitA(km, tour, t + 0.6), BruitA(km, 2.0 * tour, max(t - 0.4, 0.0)), t) - 0.5) / sqrt(t * t + (1.0 - t) * (1.0 - t));
}
// Le papier à cette place, ses fibres et ses taches brunies ; `grain`, ce qu'un lavis y dépose de plus ou de moins.
static const float3 PAPIER_NU = float3(0.97, 0.925, 0.835);
float3 Papier(float2 km, float kmParPixel, out float grain)
{
    // Deux trames tournées l'une par rapport à l'autre : leurs taches ne reviennent pas en rangées.
    float4 fin = GrainDuPapier(km, kmParPixel), large = GrainDuPapier(0.23 * float2(0.80 * km.x - 0.60 * km.y, 0.60 * km.x + 0.80 * km.y) + 7.0, 0.23 * kmParPixel), vaste = GrainDuPapier(0.097 * float2(0.95 * km.x + 0.31 * km.y, 0.95 * km.y - 0.31 * km.x), 0.097 * kmParPixel);
    grain = 0.55 * fin.r + 0.45 * large.g; float fibres = GrainDuPapier(float2(0.35 * km.x, 1.6 * km.y), kmParPixel).b;
    return _TerrePapier.rgb * PAPIER_NU * (1.0 + 0.055 * fin.a + 0.05 * fibres) * lerp(float3(1, 1, 1), float3(0.94, 0.885, 0.78), smoothstep(-0.25, 0.75, 0.75 * vaste.r + 0.55 * large.r + 0.22 * fin.b));
}
// Un lavis sur ce papier : le pigment en retient la lumière, d'autant plus qu'il y en a. Un pigment sombre y reste un peu plus sombre qu'un clair.
static const float LAVIS_D_UN_PAYS = 0.38, LAVIS_D_UN_ECLAT = 0.95;
float3 Pigment(float3 teinte) { teinte = lerp(dot(teinte, float3(0.3, 0.59, 0.11)) * float3(1.12, 0.98, 0.78), teinte, 0.72); float vif = max(teinte.r, max(teinte.g, teinte.b)); return saturate(teinte / max(lerp(1.0, vif, 0.80), 0.02)); }
float3 Lavis(float3 papier, float3 teinte, float force) { return papier * pow(max(Pigment(teinte), 0.02), max(force, 0.0)); }
// La neige que la feuille porte, de 0 à 1 : là où il gèle ce jour, et toute l'année là où même l'année gèle.
static const float3 NEIGE_DE_LA_FEUILLE = TEINTE(240, 241, 243);
float NeigeDeLaFeuille(float3 temps) { return max(smoothstep(1.0, -3.4, temps.x) * saturate(temps.z / 0.25), smoothstep(-2.2, -4.6, temps.y)); }
// Le relief estompé au sépia : l'ombre se pose en lavis brun, le jour laisse voir le papier.
float3 Estomper(float3 couleur, float3 lumiere, float force)
{
    float l = dot(lumiere, float3(0.3, 0.59, 0.11)); couleur *= lerp(float3(1, 1, 1), float3(0.50, 0.40, 0.34), force * saturate(1.0 - l)); return lerp(couleur, max(couleur, _TerrePapier.rgb * 1.04), 0.6 * force * saturate(l - 1.0));
}

// ---------- Les matières de Chambéry ----------
Texture2DArray<float4> _TerreMatieres, _TerreMatieresRelief; // la couleur et la hauteur ; la normale, la rugosité, l'occlusion
float4 _TerreCouches[9];  // pour chaque matière, l'inverse de sa couleur moyenne, puis sa couche
float _TerreDecor;        // 1 quand les matières sont là
static const int LABOUR = 0, HERBE_SECHE = 1, PRE = 2, SOUS_BOIS = 3, FALAISE = 4, ROCHER = 5, GRAVIER = 6, BOUE = 7, NEIGE = 8;
// Le grain d'une matière, 1 en moyenne : sa couleur rapportée à sa moyenne. Deux lectures du même carreau, décalées chacune d'un hasard, se relaient
// au gré d'un bruit plus large que lui : aucune rangée ne revient. `tour` : le côté, en km, qu'on donne au carreau sur la carte. Un
// carreau de peu de pixels se lirait comme un damier : le grain s'éteint avant.
static const float CARREAU_MIN_PX = 95.0, CARREAU_PLEIN_PX = 240.0;
float Relais(int m, float2 km, float tour, out float2 un, out float2 deux) { float k = 14.0 * BruitA(km, 5.3 * tour, 1.5).a, i = floor(k); un = km / tour + Hasard2(float2(i, m + 0.5)); deux = km / tour + Hasard2(float2(i + 1.0, m + 0.5)); return smoothstep(0.25, 0.75, k - i); }
float3 Grain(int m, float2 km, float tour, float kmParPixel)
{
    float force = _TerreDecor * smoothstep(CARREAU_MIN_PX, CARREAU_PLEIN_PX, tour / max(kmParPixel, 1e-4)); if (force <= 0.0) return float3(1, 1, 1);
    float4 c = _TerreCouches[m]; float n = max(log2(max(kmParPixel, 1e-4) / tour * 1024.0), 0.0); float2 un, deux; float part = Relais(m, km, tour, un, deux);
    return lerp(float3(1, 1, 1), lerp(_TerreMatieres.SampleLevel(sampler_TrilinearRepeat, float3(un, c.w), n).rgb, _TerreMatieres.SampleLevel(sampler_TrilinearRepeat, float3(deux, c.w), n).rgb, part) * c.rgb, force);
}
// La pente que sa normale ajoute au sol.
float2 Rides(int m, float2 km, float tour, float kmParPixel)
{
    float n = max(log2(max(kmParPixel, 1e-4) / tour * 1024.0), 0.0), couche = _TerreCouches[m].w; float2 un, deux; float part = Relais(m, km, tour, un, deux);
    return -_TerreDecor * (2.0 * lerp(_TerreMatieresRelief.SampleLevel(sampler_TrilinearRepeat, float3(un, couche), n).xy, _TerreMatieresRelief.SampleLevel(sampler_TrilinearRepeat, float3(deux, couche), n).xy, part) - 1.0);
}

// ---------- La lumière ----------
// De l'ouest, à mi-hauteur ; un peu chaude au soleil, un peu froide à l'ombre. 1 sur un sol plat au soleil.
#define LUMIERE (_TerreLumiere.xyz)
static const float3 CHAUDE = float3(1.07, 1.0, 0.89), FROIDE = float3(0.84, 0.95, 1.12);
float3 Lumiere(float3 normale, float auSoleil)
{
    float direct = saturate(dot(normale, LUMIERE)) / LUMIERE.y * auSoleil, ciel = 0.5 + 0.5 * normale.y;
    return 0.74 * direct * CHAUDE + 0.28 * ciel * FROIDE;
}
// Un mur que la caméra voit est à l'ombre : la terre et le ciel d'en face lui rendent assez de lumière pour qu'il garde sa couleur.
static const float3 D_EN_FACE = float3(0.30, 0.25, -0.92);
float3 LumiereDuBati(float3 normale, float auSoleil, float jour)
{
    float direct = saturate(dot(normale, LUMIERE)) / LUMIERE.y * auSoleil, ciel = 0.5 + 0.5 * normale.y;
    return 0.78 * direct * lerp(0.75, 1.0, jour) * CHAUDE + jour * (0.30 * ciel * FROIDE + 0.27 * saturate(dot(normale, D_EN_FACE)) * float3(1.04, 1.0, 0.94) + 0.05);
}

// ---------- Les ombres portées ----------
// L'image des ombres se prend le long de la lumière et se range sur le sol : une place y va avec sa hauteur, 1 au plus haut. Un pixel est
// à l'ombre quand elle garde, à sa place, plus haut que lui.
Texture2D<float> _TerreOmbrage; SamplerComparisonState sampler_LinearClampCompare;
static const float MARGE_DE_L_OMBRE_KM = 0.012;
float3 SurLOmbre(float3 p) { return float3((p.xz - p.y * LUMIERE.xz / LUMIERE.y - _TerrePortee.xy) * _TerrePortee.z, p.y * _TerrePortee.w); }
float4 VersLOmbre(float3 p) { float3 o = SurLOmbre(p); return float4(2.0 * o.x - 1.0, 1.0 - 2.0 * o.y, saturate(o.z), 1.0); }
// La part de lumière que rien n'arrête : 1 au soleil. `normale` écarte la place de ce qui la porte.
float OmbrePortee(float3 p, float3 normale)
{
    if (_TerreOmbree.y <= 0.0) return 1.0;
    p += normale * 1.6 * _TerreOmbree.x; float3 o = SurLOmbre(p); if (any(o.xy < 0.002) || any(o.xy > 0.998)) return 1.0;
    // Une tente de cinq texels sur cinq, en neuf lectures adoucies chacune entre quatre texels.
    float z = o.z + MARGE_DE_L_OMBRE_KM * _TerrePortee.w, somme = 0.0; float2 q = o.xy * _TerreOmbree.z, b = floor(q + 0.5), f = q + 0.5 - b; b -= 0.5;
    float3 px = float3(4.0 - 3.0 * f.x, 7.0, 1.0 + 3.0 * f.x), py = float3(4.0 - 3.0 * f.y, 7.0, 1.0 + 3.0 * f.y);
    float3 dx = float3((3.0 - 2.0 * f.x) / px.x - 2.0, (3.0 + f.x) / 7.0, f.x / px.z + 2.0), dy = float3((3.0 - 2.0 * f.y) / py.x - 2.0, (3.0 + f.y) / 7.0, f.y / py.z + 2.0);
    [unroll] for (int j = 0; j < 3; j++) [unroll] for (int i = 0; i < 3; i++) somme += px[i] * py[j] * _TerreOmbrage.SampleCmpLevelZero(sampler_LinearClampCompare, (b + float2(dx[i], dy[j])) * _TerreOmbree.w, z);
    return lerp(1.0, somme / 144.0, _TerreOmbree.y);
}
// L'ombre des nuages qui passent, de près seulement : 1 sans nuage. `_TerreNuages` à 0 les ôte tous.
float _TerreNuages;
float Nuages(float2 km)
{
    float vus = _TerreNuages * (1.0 - smoothstep(60.0, 104.0, _TerreVue.y)); if (vus <= 0.0) return 1.0; float2 vent = float2(0.55, 0.14) * _Time.y;
    float n = 0.62 * BruitA(km + vent, 210.0, 2.0).r + 0.38 * BruitA(km + 1.3 * vent + 40.0, 83.0, 2.0).g; return 1.0 - 0.30 * vus * smoothstep(0.52, 0.66, n);
}
// Ce que les montagnes et les nuages laissent de soleil à une place.
float SoleilIci(float2 km) { return lerp(0.36, 1.0, _TerreOmbres.SampleLevel(sampler_LinearClamp, VersLeRelief(km), 0)) * Nuages(km); }
// La lumière que reçoit le sol : son relief, l'ombre que les montagnes portent, celle des arbres et des maisons, et le peu de ciel que voit un fond de vallée ou de ravin.
float3 LumiereDuSol(float2 km, float h, float2 pente, float arete, float kmParPixel)
{
    float vigueur = 2.5 + 0.45 * clamp(log2(max(kmParPixel, 0.05) / 0.4), 0.0, 3.0); float3 normale = normalize(float3(-pente.x * vigueur, 1.0, -pente.y * vigueur));
    float2 uv = VersLeRelief(km); float creux = AltitudeDeLoin(uv, 3.6) - h, ciel = clamp(1.0 - creux / 2600.0, 0.72, 1.14) * (1.0 + 0.22 * arete);
    return Lumiere(normale, SoleilIci(km) * lerp(0.14, 1.0, OmbrePortee(float3(km.x, h * _TerreVue.z, km.y), float3(0, 1, 0)))) * ciel;
}
#endif
