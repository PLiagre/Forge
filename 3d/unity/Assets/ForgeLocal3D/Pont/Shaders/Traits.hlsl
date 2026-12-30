// Ce que l'écran trace sur la carte : la clarté de ce qu'on survole, choisit ou désigne, la bande du pays désigné, le contour de la cellule choisie et
// les cercles des lieux. De près, le sol les porte lui-même (`CarteRelief.shader`) ; sur la feuille de papier, dont les dessins couvrent le sol, une
// passe de plus les pose après eux (`TraitDeCarte.shader`). L'un et l'autre les prennent ici, du même maillage et des mêmes grilles : un trait ne
// bouge pas quand la vue passe de la terre à la feuille. Qui inclut ce fichier déclare d'abord les réglages de sa matière.
#ifndef FORGE_TRAITS
#define FORGE_TRAITS
TEXTURE2D(_Lieux); TEXTURE2D(_Palette); TEXTURE2D(_Bords); TEXTURE2D(_Frontieres); TEXTURE2D(_Pays); TEXTURE2D(_Marque);

struct A { float3 noeud : POSITION; };
struct V { float4 clip : SV_POSITION; float2 km : TEXCOORD0; };
// Un nœud impair glisse vers son voisin pair à mesure que la vue monte : au moment où le pas double, la grille est déjà la suivante.
V Vert(A a)
{
    V o; float2 n = a.noeud.xz, impair = n - 2.0 * floor(n * 0.5); n -= impair * _TerreGrille.w;
    o.km = _TerreGrille.xy + n * _TerreGrille.z;
    o.clip = TransformObjectToHClip(float3(o.km.x, _TerreVue.z > 0.0 ? HauteurDuSol(o.km) : 0.0, o.km.y)); return o;
}

// ---------- Les quatre texels autour d'une place ----------
// Le poids de chacun, et ce que chaque grille dit de lui : son lieu, son pays, sa teinte, ses distances au bord de son lieu, à la côte, à la
// frontière de son pays et au bord de la cellule choisie, en km.
struct Coins { float2 f; float poids[4], numero[4], pays[4], bord[4], cote[4], frontiere[4], marque[4]; float4 teinte[4]; };
// En km : sous ce plancher, un texel posé sur un bord ne dit plus de quel côté il est.
static const float PLANCHER = 0.02;
Coins LireLesCoins(float2 uv)
{
    Coins c; float2 p = uv * _Lieux_TexelSize.zw - 0.5, base = floor(p); c.f = p - base; int2 dernier = int2(_Lieux_TexelSize.zw) - 1; uint largeur = (uint)_Palette_TexelSize.z;
    for (int k = 0; k < 4; k++)
    {
        int2 q = clamp(int2(base) + int2(k & 1, k >> 1), int2(0, 0), dernier); c.poids[k] = ((k & 1) ? c.f.x : 1.0 - c.f.x) * ((k >> 1) ? c.f.y : 1.0 - c.f.y);
        c.numero[k] = round(LOAD_TEXTURE2D(_Lieux, q).r * 65535.0); uint n = (uint)c.numero[k]; int2 laCase = int2(n % largeur, n / largeur);
        c.teinte[k] = LOAD_TEXTURE2D(_Palette, laCase); c.pays[k] = round(LOAD_TEXTURE2D(_Pays, laCase).r * 65535.0);
        float2 b = LOAD_TEXTURE2D(_Bords, q).rg; c.bord[k] = max(_PorteeDesBords * b.r * b.r, PLANCHER); c.cote[k] = _PorteeDesBords * b.g * b.g;
        float v = LOAD_TEXTURE2D(_Frontieres, q).r, m = LOAD_TEXTURE2D(_Marque, q).r; c.frontiere[k] = _PorteeDesFrontieres * v * v; c.marque[k] = _PorteeDeLaMarque * m * m;
    }
    return c;
}
// Le lieu de la place : celui dont la distance signée à son bord, lue entre les quatre texels, est la plus grande ; le suivant est celui d'en face,
// et quand les quatre texels sont du même lieu, il n'a pas de voisin ici.
int LeLieu(Coins c, out int enFace)
{
    float vote[4]; int a, k, ici = 0;
    for (a = 0; a < 4; a++) { vote[a] = 0; for (k = 0; k < 4; k++) vote[a] += c.poids[k] * c.bord[k] * (c.numero[k] == c.numero[a] ? 1.0 : -1.0); }
    for (a = 1; a < 4; a++) if (vote[a] > vote[ici]) ici = a;
    float meilleur = -1e9; enFace = ici; for (a = 0; a < 4; a++) if (c.numero[a] != c.numero[ici] && vote[a] > meilleur) { enFace = a; meilleur = vote[a]; }
    return ici;
}

// ---------- Les distances ----------
// Une distance signée lue entre quatre texels : telle que les texels la disent, puis rapportée à sa pente, en
// km et en pixels, et ce que vaut un pixel le long de cette pente. Près du bord, la pente redresse ce que les
// coins et le plancher faussent, et le trait s'y pose ; au loin elle ne ferait qu'amplifier le grain des
// distances, et une bande ou une ligne d'eau se lit sur la distance telle quelle.
struct Lecture { float brute, km, px, pixel; };
Lecture Lire(float s[4], Coins c, float2 dx, float2 dy)
{
    float v = s[0] * c.poids[0] + s[1] * c.poids[1] + s[2] * c.poids[2] + s[3] * c.poids[3];
    float2 g = float2(lerp(s[1] - s[0], s[3] - s[2], c.f.y), lerp(s[2] - s[0], s[3] - s[1], c.f.x)) / _Pas;
    float pente = length(g); float2 n = g / max(pente, 1e-5);
    Lecture l; l.brute = v; l.km = v / max(pente, 0.2); // une pente de 1 loin des coins ; à plat, le bord est loin
    l.pixel = max(length(float2(dot(n, dx), dot(n, dy))), 1e-6); l.px = l.km / l.pixel;
    return l;
}
Lecture AuBordDuLieu(Coins c, int ici, float2 dx, float2 dy)
{
    float s[4]; for (int k = 0; k < 4; k++) s[k] = c.bord[k] * (c.numero[k] == c.numero[ici] ? 1.0 : -1.0); return Lire(s, c, dx, dy);
}
// La frontière du pays qui tient la place : la mer et les lieux sans teinte ne lui en font pas. Un tel texel n'a pas de
// distance à lui, la grille y met sa portée : il prend celle du texel de terre voisin, sans quoi la pente qu'elle ferait au
// bord de l'eau y poserait un bout de frontière.
Lecture ALaFrontiereDuPays(Coins c, int ici, float2 dx, float2 dy)
{
    float s[4];
    for (int k = 0; k < 4; k++)
    {
        int d = c.teinte[k].a > 0.5 ? k : c.teinte[k ^ 1].a > 0.5 ? (k ^ 1) : c.teinte[k ^ 2].a > 0.5 ? (k ^ 2) : ici;
        s[k] = c.frontiere[d] * ((c.pays[d] == c.pays[ici] || c.teinte[d].a < 0.5) ? 1.0 : -1.0);
    }
    return Lire(s, c, dx, dy);
}

// ---------- Les traits ----------
// Pose une encre sur ce qui est déjà peint, couleur et part multipliées : sur un sol opaque comme sur une feuille encore vide.
void Poser(inout float4 peint, float3 encre, float part) { peint = lerp(peint, float4(encre, 1.0), part); }
// Ce que couvre un trait de cette demi-largeur, à cette distance de son axe, en pixels.
float Trait(float distance, float demi) { return 1.0 - smoothstep(demi - 0.5, demi + 0.5, distance); }
// Ce que couvre le bord d'encre de la marque. La bande du pays désigné, en pixels, en deçà de sa frontière ; et la clarté que prend ce pays.
static const float ENCRE_DE_LA_MARQUE = 0.75, BANDE_PX = 4.0, CLARTE_DU_PAYS = 0.1;
// La frontière a une demi-largeur en km, tenue entre deux demi-largeurs en pixels : au plus près, un trait de plume.
static const float FRONTIERE_KM = 0.3, FRONTIERE_PX = 1.0, FRONTIERE_MAX_PX = 1.15;

// La clarté d'un lieu, par son numéro de texel et celui de son pays ; au bord de deux lieux, celle de l'un se fond dans celle de l'autre sur un pixel.
float Clarte(float numero, float lePays)
{
    return CLARTE_DU_SURVOL * Parmi(numero, _LieuxSurvoles.xy) + CLARTE_DE_LA_MARQUE * Parmi(numero, _LieuxMarques.xy) + (_PaysDesigne > 0.5 && lePays == _PaysDesigne ? CLARTE_DU_PAYS : 0.0);
}
float ClarteIci(Coins c, int ici, int enFace, float auBordPx)
{
    float clarte = c.teinte[ici].a > 0.5 ? Clarte(c.numero[ici], c.pays[ici]) : 0.0; if (enFace == ici) return clarte;
    return lerp(c.teinte[enFace].a > 0.5 ? Clarte(c.numero[enFace], c.pays[enFace]) : 0.0, clarte, saturate(0.5 + auBordPx));
}
bool EstDesigne(Coins c, int ici) { return _PaysDesigne > 0.5 && c.pays[ici] == _PaysDesigne && c.teinte[ici].a > 0.5; }
// La bande qui cerne le pays désigné, bordée d'encre, puis la frontière, à tant de pixels d'elle : ce que chacune couvre.
void TracerLaFrontiere(inout float4 peint, float px, float kmParPixel, float grain, float designe, float encree)
{
    float encre = clamp(FRONTIERE_KM / kmParPixel, FRONTIERE_PX, FRONTIERE_MAX_PX) * (1.0 + 0.5 * _TerreFeuille.x * grain);
    Poser(peint, _EncreDesCotes.rgb, designe * ENCRE_DE_LA_MARQUE * Trait(px, encre + BANDE_PX + BORD_DE_LA_MARQUE_PX));
    Poser(peint, _CouleurDuPaysDesigne.rgb, designe * Trait(px, encre + BANDE_PX));
    Poser(peint, _EncreDesFrontieres.rgb, encree * _EncreDesFrontieres.a * _ForceDesPays * Trait(px, encre));
}
// Le contour de la cellule choisie, par-dessus toute frontière et toute côte : là où s'annule la distance signée à son bord.
void TracerLaMarque(inout float4 peint, Coins c, float2 dx, float2 dy, float kmParPixel, float part)
{
    if (_LieuxMarques.x <= 0.0) return;
    float s[4]; for (int k = 0; k < 4; k++) s[k] = c.marque[k] * ((c.numero[k] >= _LieuxMarques.x && c.numero[k] <= _LieuxMarques.y) ? 1.0 : -1.0);
    float px = abs(Lire(s, c, dx, dy).px), epaisse = clamp(MARQUE_KM / kmParPixel, MARQUE_PX, MARQUE_MAX_PX);
    Poser(peint, _EncreDesCotes.rgb, part * ENCRE_DE_LA_MARQUE * Trait(px, epaisse + BORD_DE_LA_MARQUE_PX)); Poser(peint, _CouleurDeLaMarque.rgb, part * Trait(px, epaisse));
}
// Le cercle du lieu choisi, puis celui, plus fin, du lieu que la souris désigne : autour du bourg, à l'échelle où il se dessine.
void TracerLesCercles(inout float4 peint, float2 km, float2 dx, float2 dy, float kmParPixel, float part)
{
    for (int k = 0; k < 2; k++)
    {
        float4 cercle = _TerreCercles[k]; if (cercle.w <= 0.0) continue;
        float2 v = km - cercle.xy; float loin = length(v), auCercle = loin - RayonDuCercle(cercle, kmParPixel); float2 sens = v / max(loin, 1e-4);
        float px = abs(auCercle) / max(length(float2(dot(sens, dx), dot(sens, dy))), 1e-6), trait = k == 0 ? 1.7 : 1.0;
        Poser(peint, _EncreDesCotes.rgb, part * 0.7 * Trait(px, trait + 1.3)); Poser(peint, _CouleurDesCercles.rgb, part * (k == 0 ? 1.0 : 0.85) * Trait(px, trait));
    }
}
#endif
