// Un arbre de la carte (`ArbresDeCarte`) : un carré face à la caméra, qui porte l'image d'une essence prise de la hauteur la plus proche de celle
// d'où on le regarde, avec l'ombre que sa couronne se fait (`3d/local3d/carte/silhouettes.py`). Sa place se tire de son rang dans la
// grille, toujours la même pour un même arbre ; le sol dit si elle est boisée, et le climat, l'eau et le relief, son essence, ses
// feuilles et sa neige. Dans les champs, il se range le long des haies. Un arbre planté par les hommes d'un bourg vient de son plan.
Shader "Forge/ArbreDeCarte"
{
    Properties
    {
        [NoScaleOffset] _Planche("Couleur, découpe en alpha", 2D) = "black" {}
        [NoScaleOffset] _Lumieres("Soleil, ciel, feuille, neige", 2D) = "white" {}
    }
    SubShader
    {
        Tags { "RenderType" = "TransparentCutout" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest-60" }
        Cull Off
        HLSLINCLUDE
        #pragma target 4.5
        #include "../../Shaders/Terre.hlsl"
        TEXTURE2D(_Planche); SAMPLER(sampler_Planche); TEXTURE2D(_Lumieres);
        float4 _Arbres;       // l'écart des places au plus près, en km ; le niveau de la grille ; la part du passage au suivant ; les km d'un mètre d'arbre
        float4 _ArbresCadre;  // la première place de la grille, à ce niveau ; le nombre de ses colonnes ; et 1 pour les arbres plantés d'un bourg
        float _ArbresReste;   // la part des arbres qui restent quand la vue monte
        float4 _Cases;        // les colonnes et les rangées de la planche, et le côté d'une case en pixels
        float4 _Elevations;   // la hauteur de vue de chacune des quatre cases d'une silhouette
        float4 _Pleins;       // ce que valent un plein soleil et un plein ciel dans la planche
        float4 _Formes[64], _Essences[22];
        struct Plant { float2 place; float sorte, taille, numero, graine; }; StructuredBuffer<Plant> _Plants;
        static const int CHENE = 0, HETRE = 1, TILLEUL = 2, FRENE = 3, BOULEAU = 4, PEUPLIER = 5, SAULE = 6, FRUITIER = 7, MELEZE = 8, EPICEA = 9, SAPIN = 10, PIN = 11, PARASOL = 12, CYPRES = 13, OLIVIER = 14, YEUSE = 15, PALMIER = 16, BUISSON = 17, GENET = 18, BRUYERE = 19, ROSEAU = 20, PIERRES = 21;
        // Un arbre : sa place, l'altitude de son pied en mètres, son essence, sa forme, sa taille en km par mètre, et trois hasards à lui.
        struct Arbre { float2 km, uv; float h, taille, seul; int essence; float4 forme; float3 temps, hasards; float peuplement; uint lieu; };

        // ---------- Ce qui pousse où ----------
        int EnForet(float t, float pluie, float h, float r)
        {
            if (pluie < 0.34) return r < 0.42 ? YEUSE : r < 0.56 ? PARASOL : r < 0.76 ? PIN : BUISSON;
            if (t > 12.6) return r < 0.36 ? YEUSE : r < 0.52 ? PARASOL : r < 0.68 ? PIN : r < 0.86 ? CHENE : r < 0.93 ? CYPRES : OLIVIER;
            if (t > 8.2) return r < 0.34 ? CHENE : r < 0.60 ? HETRE : r < 0.73 ? TILLEUL : r < 0.84 ? FRENE : r < 0.91 ? BOULEAU : PIN;
            if (t > 4.8) return r < 0.30 ? EPICEA : r < 0.55 ? SAPIN : r < 0.80 ? HETRE : r < 0.88 ? PIN : r < 0.94 ? BOULEAU : h > 700.0 ? MELEZE : BOULEAU;
            if (h > 800.0) return r < 0.46 ? EPICEA : r < 0.84 ? MELEZE : PIN;
            return r < 0.46 ? EPICEA : r < 0.73 ? PIN : BOULEAU;
        }
        int EnHaie(float t, float pluie, float r)
        {
            if (pluie < 0.34) return r < 0.5 ? BUISSON : r < 0.8 ? OLIVIER : PALMIER;
            if (t > 12.6) return r < 0.30 ? OLIVIER : r < 0.46 ? CYPRES : r < 0.58 ? YEUSE : BUISSON;
            if (t > 6.5) return r < 0.20 ? CHENE : r < 0.34 ? FRENE : r < 0.50 ? FRUITIER : r < 0.56 ? PEUPLIER : BUISSON;
            return r < 0.45 ? BOULEAU : BUISSON;
        }
        int EnLande(float t, float pluie, float h, float r)
        {
            if (pluie < 0.34) return r < 0.72 ? BUISSON : PIERRES;
            if (t > 12.6) return r < 0.54 ? BUISSON : r < 0.70 ? GENET : r < 0.90 ? YEUSE : r < 0.95 ? CYPRES : h > 500.0 ? PIERRES : BUISSON;
            if (t > 4.8) return r < 0.46 ? BUISSON : r < 0.62 ? GENET : r < 0.82 ? BRUYERE : r < 0.92 ? PIN : r < 0.97 || h < 500.0 ? CHENE : PIERRES;
            return r < 0.42 ? BUISSON : r < 0.62 ? BRUYERE : r < 0.80 ? PIN : r < 0.93 ? (h > 800.0 ? MELEZE : BOULEAU) : PIERRES;
        }
        int AuBordDeLEau(float t, float pluie, float r) { return pluie < 0.34 ? (r < 0.75 ? PALMIER : BUISSON) : r < 0.40 ? SAULE : r < 0.72 ? PEUPLIER : r < 0.88 ? FRENE : BUISSON; }
        // Ce qu'une essence gagne sur sa vraie taille : un buisson ou un rocher de quelques mètres ne se verrait pas.
        float Grossie(int e) { return e == PIERRES ? 1.2 : e >= BUISSON ? 1.7 : e == FRUITIER || e == OLIVIER ? 1.35 : e == YEUSE ? 1.15 : 1.0; }

        // L'arbre de ce rang ; faux si sa place n'en porte pas.
        bool Naitre(uint rang, out Arbre t)
        {
            t = (Arbre)0;
            if (_ArbresCadre.w > 0.5)
            {
                Plant q = _Plants[rang]; float4 b = _TerreBourgs[(uint)q.numero]; if (_TerreBourg.y <= 0.0) return false; int facon = (int)b.w, sorte = (int)q.sorte;
                t.km = b.xy + _TerreBourg.x * q.place; t.uv = VersLeCadre(t.km); if (any(t.uv < 0.0) || any(t.uv > 1.0)) return false; t.lieu = LieuDe(t.uv); if (t.lieu == 0) return false;
                t.hasards = float3(q.graine, frac(q.graine * 17.3), frac(q.graine * 91.7)); t.h = AltitudeDuSol(t.km); t.temps = Temps(t.uv, t.h); t.seul = 1.0; t.peuplement = 0.5; float r = t.hasards.y;
                if (sorte == 0) t.essence = facon == 1 ? OLIVIER : facon == 3 ? PALMIER : FRUITIER;
                else if (sorte == 1) t.essence = facon == 1 ? (r < 0.6 ? PARASOL : YEUSE) : facon == 2 ? (r < 0.6 ? BOULEAU : FRENE) : facon == 3 ? PALMIER : r < 0.5 ? TILLEUL : r < 0.8 ? CHENE : FRENE;
                else if (sorte == 2) t.essence = facon == 1 ? CYPRES : facon == 2 ? BOULEAU : facon == 3 ? PALMIER : PEUPLIER; else t.essence = BUISSON;
                float gros = sorte == 0 ? 1.9 : sorte == 3 ? 1.2 : 0.72; t.taille = _Arbres.w * _TerreBourg.y * gros * q.taille;
            }
            else
            {
                uint colonnes = (uint)_ArbresCadre.z; int niveau = (int)_Arbres.y; int2 ij = int2(_ArbresCadre.xy) + int2(rang % colonnes, rang / colonnes), place = ij * (1 << niveau); int ou = ij.x | ij.y, persiste = ou == 0 ? 8 : firstbitlow((uint)ou);
                // Une place impaire s'efface avant le niveau suivant. Une place qui reste longtemps s'écarte d'autant plus de la grille : à aucun niveau elle ne s'y range.
                float2 h2 = Hasard2(float2(place) + 0.5); float reste = persiste == 0 ? 1.0 - smoothstep(0.25, 1.0, _Arbres.z) : 1.0; if (reste <= 0.0) return false;
                float2 km = (float2(place) + (h2 - 0.5) * 0.95 * (float)(1 << min(niveau + persiste, 3))) * _Arbres.x, uv = VersLeCadre(km); if (any(uv < 0.0) || any(uv > 1.0)) return false;
                uint lieu = LieuDe(uv); if (lieu == 0) return false; float2 pente; float h = ReliefDePres(km, pente), raide = length(pente); if (Ete(uv, h) < ETE_DES_ARBRES - 3.5) return false;
                float2 rives = AuxRives(uv); if (rives.x < 0.10) return false; float3 temps = Temps(uv, h), hasards = float3(Hasard(float2(place) + 97.5), Hasard(float2(place) + 31.5), Hasard(float2(place) + 53.5)); float tirage = Hasard(float2(place) + 211.5);
                // Quand la vue monte, chacun s'en va à son tour.
                reste *= smoothstep(0.0, 0.14, 1.14 * _ArbresReste - Hasard(float2(place) + 151.5)); if (reste <= 0.0) return false;
                Place p = NoterIci(km, uv, h, raide, temps.z, rives.y, 0.05); SolIci sol = Couvrir(km, uv, p, temps.z, rives.y, 0.05, float4(0.02, 0.012, 0.02, 0.05)); Couvert c = sol.couvert;
                float froide = temps.y + 1.8 * (p.courts.g - 0.5) + 1.2 * (hasards.y - 0.5), ete = Ete(uv, h) - ETE_DES_ARBRES, taille = lerp(0.74, 1.2, h2.y); int essence = BUISSON;
                // Un bois se tient par peuplements : dans chacun, une essence domine, d'un âge et d'une teinte à elle.
                float2 coin = floor((km + 2.6 * (p.fins.rg - 0.5) + 6.0 * (p.courts.ba - 0.5)) / 2.7); float peuplement = Hasard(coin + 301.5), amas = lerp(0.12, 1.5, smoothstep(0.34, 0.72, 0.65 * p.fins.r + 0.35 * p.courts.a)); t.seul = 1.0;
                if (c.champs > 0.5 || (c.pres > 0.5 && sol.quartiers > 0.0))
                {
                    Parcelle q = sol.parcelle; float haie = PartDesHaies(temps.z, temps.y), portee = 0.52 * _Arbres.x * (float)(1 << niveau); essence = EnHaie(froide, temps.z, hasards.x);
                    if (q.haie < haie && q.auBord < portee && tirage < 0.84) { km += q.versLeBord * (q.auBord + 0.05 * (hasards.y - 0.5)); taille *= essence == BUISSON ? 1.0 : 0.66; }
                    else if (Culture(q, temps) == 2 && q.auBord > 0.12 && tirage < 0.74) { essence = temps.y > 12.2 ? OLIVIER : FRUITIER; taille *= 0.92; }
                    else if (rives.y < 0.55 && tirage < 0.42) { essence = AuBordDeLEau(froide, temps.z, hasards.x); taille *= 0.85; }
                    else if (tirage < (c.champs > 0.5 ? 0.010 : 0.045)) taille *= 0.8; else return false;
                    uv = VersLeCadre(km); if (LieuDe(uv) == 0) return false; h = ReliefDePres(km, pente); rives = AuxRives(uv);
                }
                else if (tirage < c.bois * lerp(1.0, lerp(0.12, 0.72, smoothstep(0.35, 0.72, p.fins.r)), Clairiere(temps)) && ete > 1.5 * (h2.y - 0.5))
                {
                    t.seul = 1.0 - c.bois; bool lisiere = c.bois < 0.8 && hasards.z < 0.5; essence = lisiere && hasards.x < 0.5 ? BUISSON : EnForet(froide, temps.z, h, hasards.z < 0.64 ? Hasard(coin + 77.5) : hasards.x);
                    taille *= lerp(0.80, 1.14, peuplement) * (lisiere ? 0.72 : 1.0) * lerp(0.55, 1.0, saturate(ete / 2.4)) * lerp(0.62, 1.0, saturate((temps.z - 0.25) / 0.3));
                    if (rives.y < 0.4 && hasards.y < 0.5) essence = AuBordDeLEau(froide, temps.z, hasards.x);
                }
                else if (tirage > c.bois && tirage < c.bois + 0.62 * c.landes * amas * lerp(0.03, 1.0, pow(saturate((temps.z - 0.09) / 0.42), 1.7))) { essence = EnLande(froide, temps.z, h, 0.5 * hasards.x + 0.5 * frac(3.7 * Hasard(coin + 19.5) + 0.35 * hasards.x)); taille *= lerp(0.6, 1.45, hasards.y * hasards.y); if (essence < BUISSON) { if (ete < 0.0) return false; taille *= 0.6; } }
                else if (tirage > c.bois && tirage < c.bois + 0.62 * c.marais * lerp(0.4, 1.3, amas)) { essence = hasards.x < 0.66 ? ROSEAU : hasards.x < 0.82 ? SAULE : BUISSON; taille *= essence == SAULE ? 0.7 : 1.0; }
                else if (tirage > 1.0 - 0.07 * c.roche) { essence = PIERRES; taille *= lerp(0.5, 1.3, hasards.x * hasards.x); }
                else if (rives.y < 0.5 && tirage < c.bois + 0.30 * c.pres) { essence = AuBordDeLEau(froide, temps.z, hasards.x); taille *= 0.85; }
                else if (tirage < c.bois + 0.04 * c.pres) { essence = EnHaie(froide, temps.z, hasards.x); taille *= 0.85; } else return false;
                if (_TerreEtat.y > 0.5 && rives.y < 1.5) { float demi; if (AuCours(km, 0.0, demi) < 0.13) return false; }
                // Ni entre les maisons d'un bourg, ni sur la butte de son château ; dans ses abords, les bois s'éclaircissent.
                float4 bourg = _TerreBourgs[lieu], butte = _TerreButtes[lieu];
                if (bourg.z > 0.0 && _TerreBourg.y > 0.0)
                {
                    float s = _TerreBourg.x * max(_TerreBourg.y, 0.05); float2 v = (km - bourg.xy) / s; float d = length(v); d += 1.5 * (p.fins.g - 0.5); if (d < butte.w + 0.25 || length(v) < butte.w + 0.12 || (butte.z > 0.0 && length(v - butte.xy) < 1.2 * butte.z)) return false;
                    if (c.champs <= 0.5 && c.pres <= 0.5 && hasards.y > smoothstep(butte.w, butte.w + 1.5, d)) return false;
                }
                // Ni sur une frontière, le bord d'une terre choisie ou le cercle d'un lieu, qui se lisent entre les arbres.
                float cote = 14.0 * _Arbres.w; float2 cime = uv + float2(0.0, 0.8 * cote * _TerreCadre.w);
                if (_TerreSeule < 0.5 && min(ALaFrontiere(uv), ALaFrontiere(cime)) < max(0.30, 1.6 * _TerreVue.x)) return false;
                if (_TerreSeule < 0.5 && _TerreChoisis.x > 0.0 && min(ALaMarque(uv), ALaMarque(cime)) < _TerreVue.x * (clamp(MARQUE_KM / _TerreVue.x, MARQUE_PX, MARQUE_MAX_PX) + BORD_DE_LA_MARQUE_PX) + 0.3 * cote) return false;
                if (_TerreSeule < 0.5) for (int k = 0; k < 2; k++)
                {
                    float4 cercle = _TerreCercles[k]; if (cercle.w <= 0.0) continue; float rayon = RayonDuCercle(cercle, _TerreVue.x), large = 3.0 * _TerreVue.x + 0.3 * cote;
                    if (abs(length(km - cercle.xy) - rayon) < large || abs(length(km + float2(0.0, 0.8 * cote) - cercle.xy) - rayon) < large) return false;
                }
                t.km = km; t.uv = uv; t.lieu = lieu; t.h = AltitudeDuSol(km); t.temps = temps; t.hasards = hasards; t.peuplement = peuplement; t.essence = essence; t.taille = _Arbres.w * reste * taille * Grossie(essence);
            }
            float4 e = _Essences[t.essence]; t.forme = _Formes[(int)e.x + (int)(t.hasards.z * 0.999 * e.y)]; return true;
        }
        // L'année de ses feuilles, avancée au chaud et retardée au froid ; tous ne changent pas le même jour.
        float JourDeLArbre(Arbre t) { return fmod(_TerreDate.w + clamp((t.temps.y - 10.8) * 6.0, -40.0, 60.0) + 365.0, 365.0) + 28.0 * (t.hasards.x - 0.5); }
        bool Nu(Arbre t, float jour) { return (t.essence <= MELEZE || t.essence == BUISSON) && (jour < 102.0 || jour > 320.0) && t.temps.z > 0.3; }
        float2 DansLaPlanche(Arbre t, float colonne, bool nu, float2 coin) { float premiere = nu ? t.forme.w : t.forme.z; return (float2(fmod(premiere, _Cases.x) + colonne, floor(premiere / _Cases.x)) + lerp(0.004, 0.996, coin)) / _Cases.xy; }
        ENDHLSL
        Pass
        {
            Name "Arbre" Tags { "LightMode" = "UniversalForward" }
            AlphaToMask On
            HLSLPROGRAM
            #pragma vertex Planter
            #pragma fragment Pixel
            struct V { float4 clip : SV_POSITION; float2 uv : TEXCOORD0; nointerpolation float4 feuille : TEXCOORD1; nointerpolation float4 ton : TEXCOORD2; float4 jour : TEXCOORD3; nointerpolation float4 bande : TEXCOORD4; };
            // La couleur de ses feuilles en automne.
            static const float3 ROUX[9] = { float3(150, 108, 58), float3(178, 106, 54), float3(196, 154, 70), float3(184, 150, 74), float3(204, 158, 64), float3(202, 154, 62), float3(166, 148, 84), float3(172, 112, 58), float3(202, 156, 70) };
            V Planter(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                V o = (V)0; o.clip = float4(2, 2, 2, 1); Arbre t; if (!Naitre(rang, t)) return o; float jour = JourDeLArbre(t); bool nu = Nu(t, jour);
                // Debout face à la caméra ; son image est celle de la hauteur de vue la plus proche, et tous n'en changent pas ensemble.
                float3 pied = float3(t.km.x, t.h * _TerreVue.z, t.km.y), monde = TransformObjectToWorld(pied), droite = UNITY_MATRIX_V[0].xyz, haut = UNITY_MATRIX_V[1].xyz, vers = normalize(_WorldSpaceCameraPos - monde); float elevation = asin(saturate(vers.y)) + 0.10 * (t.hasards.y - 0.5);
                float colonne = elevation < 0.5 * (_Elevations.x + _Elevations.y) ? 0.0 : elevation < 0.5 * (_Elevations.y + _Elevations.z) ? 1.0 : elevation < 0.5 * (_Elevations.z + _Elevations.w) ? 2.0 : 3.0; float2 coin = float2(sommet & 1, sommet >> 1); float cote = t.forme.y * t.taille;
                monde += float3(0, t.forme.x * t.taille, 0) + ((coin.x - 0.5) * droite + (coin.y - 0.5) * haut) * cote; o.clip = TransformWorldToHClip(monde); o.uv = DansLaPlanche(t, colonne, nu, coin);
                // Un peu en avant de sa place : le sol ne lui coupe pas le pied.
                float4 devant = TransformWorldToHClip(monde + vers * 0.34 * cote); o.clip.z = devant.z / devant.w * o.clip.w;
                float clair = lerp(0.84, 1.18, Hasard(float2(t.hasards.x * 977.0, t.hasards.y * 613.0))) * lerp(0.88, 1.12, t.peuplement); float3 ton = clair * lerp(float3(1.0, 1.0, 1.0), lerp(float3(1.12, 1.0, 0.82), float3(0.92, 1.02, 1.0), frac(t.peuplement * 7.3)), 0.7);
                float automne = 0.0; float3 roux = 1.0;
                if (t.essence <= MELEZE || t.essence == BUISSON)
                {
                    roux = ROUX[min(t.essence, 8)] / 255.0; if (t.essence == BUISSON) roux = float3(152, 118, 68) / 255.0; roux = pow(roux, 2.2) * lerp(0.8, 1.2, t.hasards.y); automne = nu ? 0.0 : smoothstep(258.0, 288.0, jour); ton *= lerp(float3(1.26, 1.22, 0.86), float3(1, 1, 1), smoothstep(112.0, 160.0, jour));
                    // Un bouleau nu n'a de blanc que son tronc : ses rameaux sont bruns.
                    if (nu && t.essence == BOULEAU) ton = clair * float3(0.52, 0.45, 0.45);
                }
                // Au sec, la verdure tire sur le gris et l'ocre.
                float sec = saturate((0.55 - t.temps.z) / 0.35); if (t.essence != PALMIER && t.essence != PIERRES) ton *= lerp(float3(1, 1, 1), float3(1.28, 1.10, 0.92), sec); if (t.essence == PIERRES) ton = 0.58 * clair * lerp(float3(1.04, 1.0, 0.94), float3(1.44, 1.08, 0.72), sec);
                o.feuille = float4(roux, automne); o.ton = float4(ton, smoothstep(1.4, -1.6, t.temps.x + 1.6 * (t.hasards.x - 0.5)) * saturate(t.temps.z / 0.25));
                // Ce qui lui reste de soleil au pied et à la cime : l'ombre des montagnes et des nuages, celle de ses voisins.
                float large = 0.42 * cote; float3 ici = pied + float3(0, coin.y * 2.0 * t.forme.x * t.taille, 0) + LUMIERE * large; float ombre = OmbrePortee(ici, float3(0, 0, 0)); o.jour = float4(SoleilIci(t.km) * ombre, lerp(lerp(0.50, 0.92, t.seul), 1.0, smoothstep(0.0, 0.7, coin.y)), coin.y, 0);
                // La couleur du pays, comme sur le sol mais plus légère : en bande le long de sa frontière, puis partout quand la vue monte ; et la clarté d'une terre choisie ou survolée.
                float trace = 1.0 - _TerreSeule; float4 teinte = TeinteDuLieu(t.lieu); float peinte = 0.7 * _TerreTraits.z * BandeDuPays(ALaFrontiere(t.uv), _TerreVue.x); if (teinte.a < 0.95) peinte = max(peinte, LAVE_D_ECLAT);
                o.bande = float4(teinte.rgb, peinte * trace); o.jour.w = 1.0 + ECLAIRCIE * trace * (CLARTE_DU_SURVOL * Parmi(t.lieu, _TerreChoisis.zw) + CLARTE_DE_LA_MARQUE * Parmi(t.lieu, _TerreChoisis.xy)); return o;
            }
            half4 Pixel(V i) : SV_Target
            {
                float2 q = i.uv * _Cases.xy * _Cases.z; float niveau = max(0.0, 0.5 * log2(max(dot(ddx(q), ddx(q)), dot(ddy(q), ddy(q))))) - 0.35;
                float4 c = SAMPLE_TEXTURE2D_LOD(_Planche, sampler_Planche, i.uv, max(niveau, 0.0)), l = SAMPLE_TEXTURE2D_LOD(_Lumieres, sampler_Planche, i.uv, max(niveau, 0.0));
                // Une image réduite n'a plus de trous : ce qu'il reste de feuillage se tient pour plein.
                c.a = saturate(c.a * (1.0 + 0.30 * max(niveau, 0.0))); c.a = saturate((c.a - 0.40) / max(fwidth(c.a), 0.10) + 0.5); clip(c.a - 0.08);
                float gris = dot(c.rgb, float3(0.3, 0.59, 0.11)); // La feuille rousse garde le modelé de la verte, sans que les plus claires ne brûlent.
                float3 nue = lerp(c.rgb * lerp(1.0, dot(i.ton.rgb, 0.333), 0.5), lerp(c.rgb * i.ton.rgb, i.feuille.rgb * gris / (0.062 + 0.66 * gris), i.feuille.a), l.b);
                nue = lerp(nue, TEINTE(232, 238, 246), i.ton.w * smoothstep(0.18, 0.62, l.a) * 0.88); nue = lerp(nue, Laver(i.bande.rgb, nue), i.bande.a) * i.jour.w;
                float3 jour = 1.02 * l.r * _Pleins.x * i.jour.x * CHAUDE + 0.42 * l.g * _Pleins.y * i.jour.y * FROIDE; return half4(nue * jour, c.a);
            }
            ENDHLSL
        }
        Pass
        {
            // Vu de la lumière, pour son ombre (`OmbresDeCarte`).
            Name "Porter" Tags { "LightMode" = "Porter" }
            ZWrite On ZTest LEqual ColorMask 0
            HLSLPROGRAM
            #pragma vertex Planter
            #pragma fragment Decouper
            struct V { float4 clip : SV_POSITION; float2 uv : TEXCOORD0; };
            V Planter(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                V o; o.clip = float4(2, 2, 2, 1); o.uv = 0; Arbre t; if (!Naitre(rang, t)) return o; float2 coin = float2(sommet & 1, sommet >> 1); float3 droite = normalize(cross(float3(0, 1, 0), LUMIERE)), haut = cross(LUMIERE, droite);
                o.clip = VersLOmbre(float3(t.km.x, t.h * _TerreVue.z + t.forme.x * t.taille, t.km.y) + ((coin.x - 0.5) * droite + (coin.y - 0.5) * haut) * t.forme.y * t.taille); o.uv = DansLaPlanche(t, 1.0, Nu(t, JourDeLArbre(t)), coin); return o;
            }
            half4 Decouper(V i) : SV_Target { clip(SAMPLE_TEXTURE2D_LOD(_Planche, sampler_Planche, i.uv, 1.5).a - 0.45); return 0; }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly" Tags { "LightMode" = "DepthOnly" }
            ColorMask R
            HLSLPROGRAM
            #pragma vertex Planter
            #pragma fragment Profondeur
            struct V { float4 clip : SV_POSITION; float2 uv : TEXCOORD0; };
            V Planter(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                V o; o.clip = float4(2, 2, 2, 1); o.uv = 0; Arbre t; if (!Naitre(rang, t)) return o; float2 coin = float2(sommet & 1, sommet >> 1); float3 monde = TransformObjectToWorld(float3(t.km.x, t.h * _TerreVue.z + t.forme.x * t.taille, t.km.y)); monde += ((coin.x - 0.5) * UNITY_MATRIX_V[0].xyz + (coin.y - 0.5) * UNITY_MATRIX_V[1].xyz) * t.forme.y * t.taille;
                o.clip = TransformWorldToHClip(monde); o.uv = DansLaPlanche(t, 1.0, Nu(t, JourDeLArbre(t)), coin); return o;
            }
            half Profondeur(V i) : SV_Target { clip(SAMPLE_TEXTURE2D(_Planche, sampler_Planche, i.uv).a - 0.42); return i.clip.z; }
            ENDHLSL
        }
    }
}
