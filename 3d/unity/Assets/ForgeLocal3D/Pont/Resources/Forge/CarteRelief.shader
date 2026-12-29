// Le sol de la carte. Une grille de nœuds suit la vue (`SolDeCarte`), chacun levé à la hauteur du vrai relief ; tout le reste se peint
// au pixel. De près, on voit la terre : ses champs, ses prés, ses bois, sa roche, sa neige et ses eaux (`Terre.hlsl`), à la saison
// du jour. À mesure que la vue monte, la teinte de chaque lieu (`_Palette`, la couleur de son pays) revient sur ce relief :
// `_TerreVue.w` en dit la part. `_TeinteToujours` à 1 la garde à toute hauteur, pour un mode de carte qui se lit par sa couleur ; un éclat, dont
// la case de palette est moins opaque, se voit toujours.
// La teinte d'un lieu se lit dans la palette par le numéro de son texel, et son pays dans la table des pays à la même case. Les traits
// ne viennent pas de la grille mais des distances mesurées aux côtés servis (`_Bords`, `_Frontieres`) : entre quatre texels voisins,
// la distance signée à un bord se lit comme une pente, et le trait se pose là où elle s'annule, large d'un nombre de
// pixels choisi. Un bord de lieu, une côte, une frontière restent donc des traits nets à tout zoom, jamais un escalier. Du sol
// vers le dessus : la terre, sa teinte, le liseré du pays le long de sa frontière, le bord des lieux, la frontière, les lignes d'eau au large
// du rivage, la côte. `_ForceDesPays` à 0 efface le liseré et la frontière sans rien remesurer. Le bord des lieux est un trait
// léger de près, qui s'efface quand un pixel couvre plus de `BORD_LOIN_KM` : de loin, seules les frontières et la côte restent.
// La mer s'éclaircit vers le rivage et rend au large la couleur exacte de `_Mer`, celle du fond de la caméra. La mer hors de la
// carte (`_HorsCarte`, au-delà d'une coupe de la terre) est un papier qui s'estompe vers la mer du large, sans côte ni lignes
// d'eau le long de la coupe ; la terre proche d'une coupe (`_Estompe`) s'efface dans ce papier, sans trait droit. Au-delà des
// grilles, leur bord se prolonge. `_ForceDesLiseres` à 0 efface le liseré des pays sans effacer leurs frontières. La cellule marquée
// (`_LieuxMarques`, ses numéros de texel) est cernée d'un trait tiré de `_Marque`, la distance à ses côtés, côte
// comprise, par-dessus tout le reste, et bordé de l'encre des côtes pour se lire sur toute teinte. Elle s'éclaircit, comme la
// cellule sous la souris (`_LieuxSurvoles`) et le pays désigné (`_PaysDesigne`, son numéro), que cerne aussi une bande le
// long de sa frontière, bordée de même. Le sol se dessine avant tout le reste de la carte : les noms des pays s'impriment
// sur lui, puis viennent les objets posés dessus.
Shader "Forge/CarteRelief"
{
    Properties
    {
        [NoScaleOffset] _Lieux("Lieux", 2D) = "black" {}
        [NoScaleOffset] _Palette("Palette", 2D) = "black" {}
        [NoScaleOffset] _Bords("Distances au bord du lieu et à la côte", 2D) = "white" {}
        [NoScaleOffset] _Frontieres("Distances à la frontière", 2D) = "white" {}
        [NoScaleOffset] _Pays("Pays de chaque lieu", 2D) = "black" {}
        [NoScaleOffset] _TeintesDesPays("Teinte de chaque pays", 2D) = "black" {}
        _Mer("Mer au large", Color) = (0.08, 0.16, 0.3, 1)
        _Rivage("Mer au rivage", Color) = (0.2, 0.3, 0.42, 1)
        _EncreDesCotes("Encre des côtes", Color) = (0.1, 0.08, 0.06, 1)
        _EncreDesBords("Encre des bords de lieux", Color) = (0.1, 0.08, 0.06, 1)
        _EncreDesFrontieres("Encre des frontières", Color) = (0.1, 0.08, 0.06, 1)
        _EncreDesEaux("Encre des lignes d'eau", Color) = (0.5, 0.6, 0.7, 1)
        _Pas("Pas des lieux, en km", Float) = 1
        _PorteeDesBords("Portée des distances aux bords, en km", Float) = 12
        _PorteeDesFrontieres("Portée des distances aux frontières, en km", Float) = 16
        _TeinteToujours("Teinte des lieux à toute hauteur : 1, 0 de loin seulement", Float) = 0
        _ForceDesPays("Force du liseré et des frontières des pays : 0 les efface", Float) = 1
        _ForceDesLiseres("Force du liseré des pays seul : 0 l'efface", Float) = 1
        [NoScaleOffset] _HorsCarte("Mer hors de la carte, et proximité à la coupe", 2D) = "black" {}
        _Papier("Papier hors de la carte", Color) = (0.85, 0.83, 0.78, 1)
        [NoScaleOffset] _Estompe("Proximité de la terre à une coupe", 2D) = "black" {}
        [NoScaleOffset] _Marque("Distances au bord de la cellule marquée", 2D) = "white" {}
        _PorteeDeLaMarque("Portée des distances à la marque, en km", Float) = 16
        _LieuxMarques("Premier et dernier numéros de texel de la cellule marquée ; -1 sans marque", Vector) = (-1, -1, 0, 0)
        _CouleurDeLaMarque("Couleur du trait de la marque", Color) = (0.1, 0.08, 0.06, 1)
        _LieuxSurvoles("Premier et dernier numéros de texel de la cellule sous la souris ; -1 sans survol", Vector) = (-1, -1, 0, 0)
        _PaysDesigne("Numéro du pays désigné ; 0 sans lui", Float) = 0
        _CouleurDuPaysDesigne("Couleur de la bande du pays désigné", Color) = (0.82, 0.69, 0.38, 1)
        _CouleurDesCercles("Couleur du cercle d'un lieu", Color) = (0.95, 0.9, 0.81, 1)
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry-10" }
        HLSLINCLUDE
        #include "../../Shaders/Terre.hlsl"
        CBUFFER_START(UnityPerMaterial)
            float4 _Lieux_TexelSize, _Palette_TexelSize;
            float4 _Mer, _Rivage, _EncreDesCotes, _EncreDesBords, _EncreDesFrontieres, _EncreDesEaux;
            float4 _Papier, _LieuxMarques, _CouleurDeLaMarque, _LieuxSurvoles, _CouleurDuPaysDesigne, _CouleurDesCercles;
            float _Pas, _PorteeDesBords, _PorteeDesFrontieres, _TeinteToujours, _ForceDesPays;
            float _ForceDesLiseres, _PorteeDeLaMarque, _PaysDesigne;
        CBUFFER_END
        struct A { float3 noeud : POSITION; };
        struct V { float4 clip : SV_POSITION; float2 km : TEXCOORD0; };
        // Un nœud impair glisse vers son voisin pair à mesure que la vue monte : au moment où le pas double, la grille est déjà la suivante.
        V Vert(A a)
        {
            V o; float2 n = a.noeud.xz, impair = n - 2.0 * floor(n * 0.5); n -= impair * _TerreGrille.w;
            o.km = _TerreGrille.xy + n * _TerreGrille.z;
            o.clip = TransformObjectToHClip(float3(o.km.x, _TerreVue.z > 0.0 ? HauteurDuSol(o.km) : 0.0, o.km.y)); return o;
        }
        ENDHLSL
        Pass
        {
            Name "Carte" Tags { "LightMode" = "UniversalForward" }
            Cull Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vert
            #pragma fragment Frag
            TEXTURE2D(_Lieux); TEXTURE2D(_Palette);
            TEXTURE2D(_Bords); TEXTURE2D(_Frontieres); TEXTURE2D(_Pays); TEXTURE2D(_TeintesDesPays); TEXTURE2D(_HorsCarte); TEXTURE2D(_Estompe); TEXTURE2D(_Marque);
            // En km : sous ce plancher, un texel posé sur un bord ne dit plus de quel côté il est.
            static const float PLANCHER = 0.02;
            // La frontière et la côte ont une demi-largeur en km, tenue entre deux demi-largeurs en pixels : au plus près, un trait de plume.
            static const float FORCE_DU_LISERE = 0.8;
            static const float FRONTIERE_KM = 0.3, FRONTIERE_PX = 1.1, FRONTIERE_MAX_PX = 1.7, COTE_KM = 0.18, COTE_PX = 0.7, COTE_MAX_PX = 1.4, BORD_PX = 0.5;
            // Le bord des lieux : sa force de près, et les km par pixel où il commence à s'effacer, puis a disparu.
            static const float BORD_PRES = 0.32, BORD_PRES_KM = 0.35, BORD_LOIN_KM = 1.4;
            // Les lignes d'eau, en km du rivage, et ce que chacune couvre de la mer ; elles s'effacent quand un pixel
            // dépasse le km, où elles se toucheraient.
            static const float3 EAUX_KM = float3(2.5, 5.5, 9.0), EAUX = float3(0.34, 0.22, 0.12);

            // Ce que couvre le bord d'encre de la marque. La bande du pays désigné, en pixels, en deçà de sa frontière.
            static const float ENCRE_DE_LA_MARQUE = 0.75, BANDE_PX = 4.0;
            // Le cercle d'un lieu ne descend pas sous ce rayon, en pixels.
            static const float CERCLE_MIN_PX = 11.0;
            // La clarté que prend un pays désigné.
            static const float CLARTE_DU_PAYS = 0.1;
            // Le papier hors de la carte : la part de la mer du large qu'il a pris au plus loin de la coupe.
            static const float PAPIER_AU_LARGE = 0.1;
            // Les km par pixel où la terre commence à se fondre dans sa teinte moyenne, puis s'y est fondue.
            static const float FOND_PRES_KM = 0.5, FOND_LOIN_KM = 1.8;
            // Ce qu'un cours d'eau ou un lac couvre d'une terre teinte : sa couleur s'y lit encore, sans rivaliser avec celle des pays.
            static const float EAU_SUR_TEINTE = 0.8;
            // De près, ce que la bande d'un pays couvre de l'eau : une frontière suit souvent une rivière, qui se lit alors en travers d'elle.
            static const float BANDE_SUR_L_EAU = 0.2;
            // La teinte d'un lieu posée sur la terre : elle en garde l'ombre et un peu du dessin.
            float3 Teindre(float4 caseDePalette, float3 terre, float3 lumiere)
            {
                float teintee = max(_TerreVue.w, _TeinteToujours), part = COUVRE * teintee; float3 posee = caseDePalette.rgb * lerp(float3(1, 1, 1), lumiere, 0.85);
                if (caseDePalette.a < 0.95) { part = lerp(LAVE_D_ECLAT, max(part, COUVRE_D_ECLAT), teintee); posee = lerp(Laver(caseDePalette.rgb, terre), posee, teintee); }
                return lerp(terre, posee, part * (1.0 - _TerreSeule));
            }

            // ---------- La terre de près ----------
            // L'année du blé : de 0 à 1 à partir de ce jour, en tant de jours.
            float Depuis(float jour, float debut, float duree) { return smoothstep(debut, debut + duree, jour); }
            // Les trois soles d'un finage, au fil de l'année : le blé d'hiver, le blé de mars, la jachère.
            float3 Sole(float sole, float jour)
            {
                const float3 TENDRE = TEINTE(126, 138, 72), VERT = TEINTE(108, 132, 54), OR = TEINTE(212, 180, 104), CHAUME = TEINTE(196, 172, 120), LABOUR = TEINTE(128, 100, 70), FRICHE = TEINTE(146, 140, 88);
                float3 c;
                if (sole < 1.0) { c = lerp(TENDRE, VERT, Depuis(jour, 80, 40)); c = lerp(c, OR, Depuis(jour, 152, 38)); c = lerp(c, CHAUME, Depuis(jour, 212, 22)); c = lerp(c, LABOUR, Depuis(jour, 256, 22)); return lerp(c, TENDRE, Depuis(jour, 304, 40)); }
                if (sole < 2.0) { c = lerp(LABOUR, TENDRE, Depuis(jour, 92, 32)); c = lerp(c, VERT, Depuis(jour, 126, 26)); c = lerp(c, OR * 0.93, Depuis(jour, 168, 38)); c = lerp(c, CHAUME, Depuis(jour, 226, 22)); return lerp(c, LABOUR, Depuis(jour, 300, 40)); }
                c = lerp(FRICHE * 0.9, TENDRE, Depuis(jour, 95, 30)); c = lerp(c, LABOUR * 1.12, Depuis(jour, 160, 24)); c = lerp(c, FRICHE, Depuis(jour, 205, 40)); return lerp(c, LABOUR, Depuis(jour, 262, 24));
            }
            // Les champs d'un finage : des blocs d'une même sole, coupés en parcelles d'un demi-kilomètre couchées dans le même sens.
            float3 LesChamps(float2 km, float kmParPixel, float jour, float4 longs)
            {
                float de_loin = smoothstep(0.22, 0.6, kmParPixel); float3 moyenne = (Sole(0.5, jour) + Sole(1.5, jour) + Sole(2.5, jour)) / 3.0;
                if (de_loin >= 1.0) return moyenne;
                float2 finage = floor(km / 6.7 + 0.9 * (longs.gb - 0.5)); float angle = 3.1416 * Hasard(finage + 0.5), co, si; sincos(angle, si, co);
                float2 q = float2(co * km.x + si * km.y, co * km.y - si * km.x) / float2(1.05, 0.5); float cle = finage.x * 17.0 + finage.y * 131.0;
                q.x += 0.7 * Hasard(float2(floor(q.y / 3.0), cle)); float2 bloc = floor(q / float2(2.0, 3.0)), parcelle = floor(q), f = q - parcelle;
                float3 c = Sole(3.0 * Hasard(bloc + cle), jour + 12.0 * (Hasard(bloc + cle + 5.0) - 0.5)); c *= 0.88 + 0.24 * Hasard(parcelle + cle + 0.5);
                float bord = min(min(f.x, 1.0 - f.x) * 1.05, min(f.y, 1.0 - f.y) * 0.5); c = lerp(c, TEINTE(92, 92, 56), 0.5 * (1.0 - smoothstep(0.02, 0.02 + max(0.03, kmParPixel), bord)));
                return lerp(c, moyenne, de_loin);
            }
            // La couleur du sol d'une place, sans la lumière ; et la pente que sa matière y ajoute.
            float3 LaTerre(float2 km, float2 uv, float h, float2 pente, float kmParPixel, float eauKm, out float2 rides)
            {
                float raide = length(pente), jourDeLAn = _TerreDate.w; float3 temps = Temps(uv, h); float pluie = temps.z; rides = 0;
                Place ici = NoterIci(km, uv, h, raide, pluie, eauKm, kmParPixel); Notes n = ici.notes; float4 longs = ici.longs, courts = ici.courts, fins = ici.fins;
                float4 flou = max(float4(0.03, 0.012, 0.02, 0.03), 0.7 * float4(fwidth(n.sec), fwidth(n.ecart), fwidth(n.herbe), fwidth(n.nu)));
                Couvert c = Partager(n, LireLesSeuils(uv), flou);
                // Là où l'année est plus chaude, elle avance ; au froid, elle retarde.
                float jour = fmod(jourDeLAn + clamp((temps.y - 10.8) * 6.0, -40.0, 60.0) + 365.0, 365.0), ete = smoothstep(105.0, 150.0, jour) * (1.0 - smoothstep(268.0, 312.0, jour));
                float sec = saturate((0.62 - pluie) / 0.3) * smoothstep(150.0, 200.0, jour) * (1.0 - smoothstep(290.0, 330.0, jour)), aride = saturate((0.34 - pluie) / 0.2), desert = saturate((0.17 - pluie) / 0.09);
                float3 couleur = 0;
                if (c.champs > 0.004) couleur += c.champs * LesChamps(km, kmParPixel, jour, longs) * lerp(float3(1, 1, 1), Grain(LABOUR, km, 5.3, kmParPixel), 0.45);
                if (c.pres > 0.004)
                {
                    float3 pres = lerp(TEINTE(136, 130, 86), TEINTE(120, 136, 70), ete); pres = lerp(pres, TEINTE(172, 160, 98), 0.75 * sec);
                    couleur += c.pres * pres * (0.86 + 0.28 * fins.r) * lerp(float3(1, 1, 1), Grain(PRE, km, 6.1, kmParPixel), 0.7);
                }
                if (c.bois > 0.004)
                {
                    float3 feuillus = lerp(TEINTE(104, 90, 72), TEINTE(100, 122, 62), smoothstep(98.0, 132.0, jour)); feuillus = lerp(feuillus, TEINTE(74, 92, 50), smoothstep(135.0, 175.0, jour));
                    feuillus = lerp(feuillus, TEINTE(138, 108, 66), smoothstep(262.0, 292.0, jour)); feuillus = lerp(feuillus, TEINTE(104, 90, 72), smoothstep(306.0, 334.0, jour));
                    float froid = saturate((8.2 - temps.y) / 3.5 + 0.5 * (courts.g - 0.5)); float3 bois = lerp(feuillus, TEINTE(54, 68, 48), froid);
                    couleur += c.bois * bois * (0.68 + 0.5 * fins.g * (0.6 + 0.8 * fins.b)) * lerp(float3(1, 1, 1), Grain(SOUS_BOIS, km, 4.3, kmParPixel), 0.5);
                }
                if (c.landes > 0.004)
                {
                    float alpin = saturate((5.0 - temps.y) / 3.0); float3 landes = lerp(TEINTE(146, 128, 90), TEINTE(140, 134, 82), ete); landes = lerp(landes, lerp(TEINTE(150, 138, 98), TEINTE(128, 136, 80), ete), alpin);
                    landes = lerp(landes, TEINTE(186, 166, 116), 0.7 * sec); landes = lerp(landes, TEINTE(200, 178, 130), aride); landes = lerp(landes, TEINTE(218, 190, 138), desert);
                    couleur += c.landes * landes * (0.86 + 0.28 * fins.b) * lerp(float3(1, 1, 1), Grain(HERBE_SECHE, km, 7.3, kmParPixel), 0.6);
                }
                if (c.marais > 0.004)
                {
                    float mare = smoothstep(0.55, 0.62, fins.a); float3 marais = lerp(lerp(TEINTE(128, 122, 80), TEINTE(98, 110, 70), ete), TEINTE(74, 94, 98), 0.7 * mare);
                    couleur += c.marais * marais * lerp(float3(1, 1, 1), Grain(PRE, km, 5.1, kmParPixel), 0.6);
                }
                if (c.roche > 0.004)
                {
                    // Sous la limite des arbres, la roche ne perce que par bancs dans l'herbe rase ; plus haut, elle est nue.
                    float nue = max(saturate((4.4 - temps.y + 1.6 * (courts.r - 0.5)) / 3.0), max(aride, smoothstep(0.35, 0.6, raide)));
                    float3 pierre = lerp(TEINTE(132, 124, 116), TEINTE(178, 150, 116), aride), rase = lerp(TEINTE(152, 142, 104), TEINTE(140, 142, 92), ete);
                    float3 roche = lerp(lerp(rase, pierre, 0.25 + 0.6 * smoothstep(0.5, 0.75, fins.a)), pierre, nue) * (0.84 + 0.32 * lerp(fins.r, courts.a, 0.4));
                    // La falaise de Chambéry tire sur le mauve et l'ocre : on n'en garde presque que les clairs et les sombres.
                    float3 grainDeRoche = Grain(FALAISE, km, 13.0, kmParPixel); grainDeRoche = lerp(dot(grainDeRoche, float3(0.3, 0.59, 0.11)).xxx, grainDeRoche, 0.3);
                    couleur += c.roche * roche * lerp(float3(1, 1, 1), grainDeRoche, 0.85); rides += c.roche * lerp(0.35, 1.0, nue) * (0.42 * Rides(FALAISE, km, 13.0, kmParPixel) + 0.3 * Rides(ROCHER, km, 5.1, kmParPixel));
                }
                // De loin, un champ et un bois tiennent dans un pixel : la terre se fond dans sa teinte moyenne, et ne sème plus de taches sous la couleur des pays.
                couleur = lerp(couleur, lerp(lerp(TEINTE(138, 136, 88), TEINTE(196, 176, 126), aride), TEINTE(214, 188, 138), desert), lerp(smoothstep(FOND_PRES_KM, FOND_LOIN_KM, kmParPixel), 1.0, 0.85 * _TerreVue.w));
                // La neige : là où il gèle ce jour, moins sur ce qui est raide ; et toute l'année là où même l'année gèle.
                float grain = 2.4 * (courts.b - 0.5) + 1.8 * (fins.a - 0.5), tient = smoothstep(1.3, 0.5, raide);
                float dHiver = smoothstep(1.2, -1.8, temps.x + grain) * lerp(0.3, 1.0, tient) * saturate(pluie / 0.25), glaciers = smoothstep(-2.2, -4.6, temps.y + 0.8 * grain) * lerp(0.12, 1.0, tient);
                float neige = max(dHiver * (1.0 - 0.42 * c.bois), glaciers);
                if (neige > 0.004) { couleur = lerp(couleur, TEINTE(236, 240, 247) * lerp(float3(1, 1, 1), Grain(NEIGE, km, 8.0, kmParPixel), 0.35), neige); rides *= 1.0 - 0.6 * neige; }
                return couleur;
            }

            // Une distance signée lue entre quatre texels : telle que les texels la disent, puis rapportée à sa pente, en
            // km et en pixels, et ce que vaut un pixel le long de cette pente. Près du bord, la pente redresse ce que les
            // coins et le plancher faussent, et le trait s'y pose ; au loin elle ne ferait qu'amplifier le grain des
            // distances, et une bande ou une ligne d'eau se lit sur la distance telle quelle.
            struct Lecture { float brute, km, px, pixel; };
            Lecture Lire(float s[4], float poids[4], float2 f, float2 dx, float2 dy)
            {
                float v = s[0] * poids[0] + s[1] * poids[1] + s[2] * poids[2] + s[3] * poids[3];
                float2 g = float2(lerp(s[1] - s[0], s[3] - s[2], f.y), lerp(s[2] - s[0], s[3] - s[1], f.x)) / _Pas;
                float pente = length(g); float2 n = g / max(pente, 1e-5);
                Lecture l; l.brute = v; l.km = v / max(pente, 0.2); // une pente de 1 loin des coins ; à plat, le bord est loin
                l.pixel = max(length(float2(dot(n, dx), dot(n, dy))), 1e-6); l.px = l.km / l.pixel;
                return l;
            }
            // Une eau vue de près : claire à ses bords, où le fond se devine, sombre en son milieu, et ridée d'un vent qui passe ; de plus
            // haut, un aplat. `fond` va de 0 à la rive à 1 au plus profond ; `houle` est la force des rides, et `ampleur` leur taille.
            float3 Rider(float3 eau, float fond, float houle, float ampleur, float2 km, float pres)
            {
                if (pres <= 0.0) return eau;
                // Deux trains de rides, étirés chacun en travers de son vent et de biais l'un sur l'autre.
                float2 un = float2(dot(km, float2(0.35, 0.94)) + 0.010 * _Time.y, 2.6 * dot(km, float2(-0.94, 0.35))), deux = float2(dot(km, float2(0.82, -0.57)) - 0.008 * _Time.y, 2.2 * dot(km, float2(0.57, 0.82)));
                float rides = Bruit(un, 9.7 * ampleur).b + Bruit(deux, 6.1 * ampleur).r - 1.0;
                return eau * lerp(float3(1, 1, 1), lerp(float3(1.24, 1.20, 1.08), float3(0.74, 0.83, 0.90), fond) * (1.0 + houle * rides), pres);
            }
            // Ce que couvre un trait de cette demi-largeur, à cette distance de son axe, en pixels.
            float Trait(float distance, float demi) { return 1.0 - smoothstep(demi - 0.5, demi + 0.5, distance); }

            // La clarté d'un lieu, par son numéro de texel et celui de son pays.
            float Clarte(float numero, float lePays)
            {
                return CLARTE_DU_SURVOL * Parmi(numero, _LieuxSurvoles.xy) + CLARTE_DE_LA_MARQUE * Parmi(numero, _LieuxMarques.xy) + (_PaysDesigne > 0.5 && lePays == _PaysDesigne ? CLARTE_DU_PAYS : 0.0);
            }

            half4 Frag(V i) : SV_Target
            {
                // Les quatre texels autour du point, le poids de chacun, et ce que chaque grille dit d'eux.
                float2 km = i.km, uv = VersLeCadre(km), p = uv * _Lieux_TexelSize.zw - 0.5, base = floor(p), f = p - base;
                int2 dernier = int2(_Lieux_TexelSize.zw) - 1; uint largeurPalette = (uint)_Palette_TexelSize.z;
                float poids[4] = { (1 - f.x) * (1 - f.y), f.x * (1 - f.y), (1 - f.x) * f.y, f.x * f.y };
                float numero[4], pays[4], bord[4], cote[4], frontiere[4], marque[4], s[4], vote[4]; float4 teinte[4];
                int k, a;
                for (k = 0; k < 4; k++)
                {
                    int2 q = clamp(int2(base) + int2(k & 1, k >> 1), int2(0, 0), dernier);
                    numero[k] = round(LOAD_TEXTURE2D(_Lieux, q).r * 65535.0);
                    uint n = (uint)numero[k]; int2 rangee = int2(n % largeurPalette, n / largeurPalette);
                    teinte[k] = LOAD_TEXTURE2D(_Palette, rangee);
                    pays[k] = round(LOAD_TEXTURE2D(_Pays, rangee).r * 65535.0);
                    float2 b = LOAD_TEXTURE2D(_Bords, q).rg; float v = LOAD_TEXTURE2D(_Frontieres, q).r;
                    bord[k] = max(_PorteeDesBords * b.r * b.r, PLANCHER); cote[k] = _PorteeDesBords * b.g * b.g;
                    frontiere[k] = _PorteeDesFrontieres * v * v;
                    float m = LOAD_TEXTURE2D(_Marque, q).r; marque[k] = _PorteeDeLaMarque * m * m;
                }
                // Une caméra qui montre la terre seule n'en couvre rien : ni teinte, ni trait, ni terre éclaircie.
                float trace = 1.0 - _TerreSeule, toujours = _TeinteToujours * trace;
                // Ce qu'un pixel de l'écran couvre de la carte.
                float2 dx = ddx(km), dy = ddy(km); float kmParPixel = max(max(length(dx), length(dy)), 1e-6);

                // Le lieu du point : celui dont la distance signée à son bord, lue entre les quatre texels, est la
                // plus grande ; le suivant est celui d'en face, et quand les quatre texels sont du même lieu, il n'a
                // pas de voisin ici.
                for (a = 0; a < 4; a++)
                {
                    vote[a] = 0;
                    for (k = 0; k < 4; k++) vote[a] += poids[k] * bord[k] * (numero[k] == numero[a] ? 1.0 : -1.0);
                }
                int ici = 0;
                for (a = 1; a < 4; a++) if (vote[a] > vote[ici]) ici = a;
                float leNumero = numero[ici], meilleur = -1e9; int enFace = ici;
                for (a = 0; a < 4; a++) if (numero[a] != leNumero && vote[a] > meilleur) { enFace = a; meilleur = vote[a]; }
                bool voisine = enFace != ici;
                for (k = 0; k < 4; k++) s[k] = bord[k] * (numero[k] == leNumero ? 1.0 : -1.0);
                Lecture auBord = Lire(s, poids, f, dx, dy);
                bool terre = teinte[ici].a > 0.5, terreIci = terre || (voisine && teinte[enFace].a > 0.5);

                // Le relief, creusé de près des sillons de ses versants ; sa pente dessinée croît quand la vue s'éloigne et le lisse.
                float2 pente; float h = Relief(km, kmParPixel, pente), raide = length(pente), pres = 1.0 - smoothstep(0.12, 0.42, kmParPixel);
                float2 rives = AuxRives(uv); float demi, auCours = _TerreEtat.y > 0.5 ? AuCours(km, 0.0, demi) : 1e3, eau = min(rives.x, auCours);
                float3 nue = TEINTE(150, 144, 104); float2 pentePeinte = pente, rides = 0; if (terreIci && _TerreEtat.x > 0.5) nue = LaTerre(km, uv, h, pente, kmParPixel, rives.y, rides);
                // Au pied d'un bourg, l'herbe est usée : la terre battue de ses rues et de ses abords.
                float auBourg = AuBourg(km, (uint)leNumero); if (auBourg < 1.6)
                {
                    float4 bosses = Bruit(km, 3.7); float battue = (1.0 - smoothstep(0.62, 1.12, auBourg + 0.5 * (bosses.g - 0.5))) * 0.86 * _TerreBourg.y;
                    nue = lerp(nue, lerp(TEINTE(168, 146, 112), TEINTE(140, 118, 88), bosses.r) * lerp(float3(1, 1, 1), Grain(BOUE, km, 3.1, kmParPixel), 0.6), battue);
                }
                if (terreIci && pres > 0.0 && raide > 0.01)
                {
                    float2 travers = float2(-pente.y, pente.x) / raide; float ampleur = pres * saturate(raide / 0.12) * saturate(eau / 0.6) * min(raide, 0.55);
                    pentePeinte += ampleur * (0.15 * Sillons(km / 1.9, travers, 7.0).yz + 0.10 * Sillons(km / 0.8, travers, 7.0).yz * (1.0 - smoothstep(0.07, 0.2, kmParPixel)));
                }
                pentePeinte += rides * (1.0 - smoothstep(0.3, 0.9, kmParPixel));
                float vigueur = 2.3 + 0.45 * clamp(log2(max(kmParPixel, 0.05) / 0.4), 0.0, 3.0);
                float3 normale = normalize(float3(-pentePeinte.x * vigueur, 1.0, -pentePeinte.y * vigueur));
                float2 uvRelief = VersLeRelief(km); float portee = _TerreOmbres.Sample(sampler_TrilinearClamp, uvRelief);
                // Un fond de vallée voit moins de ciel qu'une crête : ce que l'altitude perd sur celle d'alentour.
                float creux = AltitudeDeLoin(uvRelief, 3.6) - h, ciel = clamp(1.0 - creux / 2600.0, 0.72, 1.14);
                float3 lumiere = Lumiere(normale, lerp(0.42, 1.0, portee)) * ciel;

                // De près, toute eau proche d'une terre a la couleur des rivières et des lacs ; de loin, celle que l'interface donne au rivage.
                float3 douce = lerp(lerp(_Rivage.rgb, TEINTE(98, 134, 146), 0.6) * 0.98, _Rivage.rgb, max(_TerreVue.w, toujours)), mer = lerp(douce, _Mer.rgb, _TerreLoin.Sample(sampler_LinearClamp, uv).x);
                // Hors de la carte, le papier : la grille dit de 0 à 1 où l'on est autour de la coupe, à mi-chemin sur elle, et la mer
                // s'y fond sans marche ; plus loin, le papier fonce à peine.
                // L'estompe vaut 1 de part et d'autre de la coupe : un pixel que la grille des lieux, plus fine, donne à la mer
                // contre la coupe y prend aussi le papier, au lieu d'y tirer un pointillé de rivage.
                float estompe = smoothstep(0.0, 1.0, SAMPLE_TEXTURE2D(_Estompe, sampler_LinearClamp, uv).r);
                float2 auDela = SAMPLE_TEXTURE2D(_HorsCarte, sampler_LinearClamp, uv).rg; float hors = max(smoothstep(0.0, 1.0, auDela.r), estompe);
                for (k = 0; k < 4; k++) s[k] = cote[k] * (numero[k] != 0 ? 1.0 : -1.0);
                Lecture aLaCote = Lire(s, poids, f, dx, dy);
                if (aLaCote.px < 1.0) mer = Rider(mer, smoothstep(0.0, 2.5, -aLaCote.km), lerp(0.4, 0.2, smoothstep(2.0, 9.0, -aLaCote.km)), 4.3, km, pres);
                mer = lerp(mer, lerp(_Papier.rgb, _Mer.rgb, PAPIER_AU_LARGE * (1.0 - auDela.g)), hors);

                // La terre nue, puis ses eaux douces : un cours plus fin qu'un pixel s'efface au lieu de papilloter.
                float3 paysage = mer, onde = douce; float mouille = 0.0;
                if (terreIci)
                {
                    paysage = nue * lumiere;
                    float mince = max(0.62 * kmParPixel, 0.0), cours = _TerreEtat.y > 0.5 ? AuCours(km, mince, demi) : 1e3, visible = smoothstep(0.10, 0.34, demi / kmParPixel);
                    float rive = saturate(0.5 - cours / kmParPixel) * visible, lac = saturate(0.5 - rives.x / kmParPixel);
                    paysage = lerp(paysage, paysage * 0.72, 0.6 * pres * visible * (1.0 - smoothstep(0.0, 0.22, cours)));
                    mouille = max(rive, lac); onde = douce * (0.88 + 0.12 * lumiere.g);
                    if (mouille > 0.0) onde = Rider(onde, max(smoothstep(0.0, 0.9, -cours / max(demi, 1e-3)), smoothstep(0.0, 0.7, -rives.x)), 0.45, 1.0, km, pres * smoothstep(0.8, 2.5, max(demi, -rives.x) / kmParPixel));
                    paysage = lerp(paysage, onde, mouille);
                }

                // La teinte du lieu, fondue sur un pixel dans celle d'en face ; un lieu sans teinte rend la mer.
                float3 couleur = terre ? Teindre(teinte[ici], paysage, lumiere) : mer;
                if (voisine)
                {
                    // La terre d'en face, estompée comme elle le sera chez elle : contre la coupe, la mer n'en tire pas un liseré.
                    float3 autre = teinte[enFace].a > 0.5 ? lerp(Teindre(teinte[enFace], paysage, lumiere), _Papier.rgb, estompe) : mer;
                    couleur = lerp(autre, couleur, saturate(0.5 + auBord.px));
                }
                couleur = lerp(couleur, onde, mouille * EAU_SUR_TEINTE * max(_TerreVue.w, toujours));
                // Ce que le joueur survole, choisit ou désigne s'éclaircit sans changer de teinte ; son bord est fondu comme elle. Une terre nue prend plus de
                // lumière ; une terre teinte, un peu de blanc.
                float clarte = terre ? Clarte(leNumero, pays[ici]) : 0.0;
                if (voisine) clarte = lerp(teinte[enFace].a > 0.5 ? Clarte(numero[enFace], pays[enFace]) : 0.0, clarte, saturate(0.5 + auBord.px));
                couleur = lerp(couleur * (1.0 + ECLAIRCIE * clarte * trace), lerp(couleur, float3(1.0, 1.0, 1.0), clarte * trace), max(_TerreVue.w, toujours));

                // La frontière du pays qui tient le point : la mer et les lieux sans teinte ne lui en font pas. Un tel texel n'a pas de
                // distance à lui, la grille y met sa portée : il prend celle du texel de terre voisin, sans quoi la pente qu'elle ferait au
                // bord de l'eau y poserait un bout de frontière.
                float lePays = pays[ici];
                for (k = 0; k < 4; k++)
                {
                    int d = teinte[k].a > 0.5 ? k : teinte[k ^ 1].a > 0.5 ? (k ^ 1) : teinte[k ^ 2].a > 0.5 ? (k ^ 2) : ici;
                    s[k] = frontiere[d] * ((pays[d] == lePays || teinte[d].a < 0.5) ? 1.0 : -1.0);
                }
                Lecture aLaFrontiere = Lire(s, poids, f, dx, dy);
                uint c = (uint)lePays;
                float3 teinteDuPays = LOAD_TEXTURE2D(_TeintesDesPays, int2(c % largeurPalette, c / largeurPalette)).rgb;
                float bande = saturate(1.0 - aLaFrontiere.brute / LargeurDuLisere(kmParPixel));
                float surTerre = terre ? 1.0 : 0.0;
                // De près, où la terre est nue, la bande porte la couleur du pays elle-même ; de loin, sur cette couleur, celle de son liseré.
                float teintee = max(_TerreVue.w, toujours); float3 deLaBande = lerp(teinte[ici].a < 0.95 ? teinteDuPays : teinte[ici].rgb, teinteDuPays, teintee); bande = lerp(sqrt(bande), bande, teintee);
                float3 peinte = deLaBande * lerp(float3(1, 1, 1), lumiere, 0.7), lavis = Laver(deLaBande, couleur);
                couleur = lerp(couleur, lerp(lavis, peinte, teintee), lerp(1.0, BANDE_SUR_L_EAU, mouille * (1.0 - teintee)) * surTerre * (c > 0 ? 1.0 : 0.0) * lerp(LAVIS, FORCE_DU_LISERE, teintee) * bande * _ForceDesPays * _ForceDesLiseres * trace);
                // Le bord entre deux lieux de terre, léger de près, effacé de loin.
                float entreTerres = voisine && teinte[enFace].a > 0.5 ? surTerre : 0.0;
                couleur = lerp(couleur, _EncreDesBords.rgb, trace * entreTerres * BORD_PRES * (1.0 - mouille) * (1.0 - smoothstep(BORD_PRES_KM, BORD_LOIN_KM, kmParPixel)) * Trait(auBord.px, BORD_PX));
                float designe = _PaysDesigne > 0.5 && lePays == _PaysDesigne ? surTerre * trace : 0.0, encre = clamp(FRONTIERE_KM / kmParPixel, FRONTIERE_PX, FRONTIERE_MAX_PX);
                couleur = lerp(couleur, _EncreDesCotes.rgb, designe * ENCRE_DE_LA_MARQUE * Trait(aLaFrontiere.px, encre + BANDE_PX + BORD_DE_LA_MARQUE_PX));
                couleur = lerp(couleur, _CouleurDuPaysDesigne.rgb, designe * Trait(aLaFrontiere.px, encre + BANDE_PX));
                couleur = lerp(couleur, _EncreDesFrontieres.rgb, trace * surTerre * _EncreDesFrontieres.a * _ForceDesPays * Trait(aLaFrontiere.px, encre));
                // Près d'une coupe, la terre, son liseré et ses frontières s'effacent dans le papier d'au-delà : sur la coupe, c'est déjà lui.
                couleur = lerp(couleur, _Papier.rgb, surTerre * estompe);

                // La côte, et au large les lignes d'eau qui la suivent.
                float3 auLarge = abs(-aLaCote.brute - EAUX_KM) / aLaCote.pixel;
                // Ni lignes d'eau ni côte contre le papier : la coupe n'est pas un rivage, ni de son côté de mer, ni de son côté de terre estompée.
                float pasDeRivage = 1.0 - hors;
                float eaux = dot(EAUX, saturate(1.2 - auLarge)) * (1.0 - smoothstep(0.6, 1.1, kmParPixel)) * pasDeRivage;
                couleur = lerp(couleur, _EncreDesEaux.rgb, eaux);
                // Là où un cours large se jette dans l'eau, le trait de la côte s'ouvre.
                float ouverte = saturate(0.5 - auCours / kmParPixel) * smoothstep(0.6, 1.6, demi / kmParPixel);
                couleur = lerp(couleur, _EncreDesCotes.rgb, _EncreDesCotes.a * pasDeRivage * (1.0 - ouverte) * Trait(abs(aLaCote.px), clamp(COTE_KM / kmParPixel, COTE_PX, COTE_MAX_PX)));

                // Le trait de la marque, par-dessus tout : là où s'annule la distance signée au bord de la cellule marquée.
                for (k = 0; k < 4; k++) s[k] = marque[k] * ((numero[k] >= _LieuxMarques.x && numero[k] <= _LieuxMarques.y) ? 1.0 : -1.0);
                Lecture aLaMarque = Lire(s, poids, f, dx, dy);
                float marquee = _LieuxMarques.x > 0.0 ? trace : 0.0, epaisse = clamp(MARQUE_KM / kmParPixel, MARQUE_PX, MARQUE_MAX_PX);
                couleur = lerp(couleur, _EncreDesCotes.rgb, marquee * ENCRE_DE_LA_MARQUE * Trait(abs(aLaMarque.px), epaisse + BORD_DE_LA_MARQUE_PX));
                couleur = lerp(couleur, _CouleurDeLaMarque.rgb, marquee * Trait(abs(aLaMarque.px), epaisse));
                // Le cercle du lieu choisi, puis celui, plus fin, du lieu que la souris désigne : autour du bourg, à l'échelle où il se dessine.
                for (k = 0; k < 2; k++)
                {
                    float4 cercle = _TerreCercles[k]; if (cercle.w * trace <= 0.0) continue;
                    float2 v = km - cercle.xy; float loin = length(v), auCercle = (loin - max(cercle.z * _TerreBourg.x * max(_TerreBourg.y, 0.05), CERCLE_MIN_PX * kmParPixel)); float2 sens = v / max(loin, 1e-4);
                    float px = abs(auCercle) / max(length(float2(dot(sens, dx), dot(sens, dy))), 1e-6), trait = k == 0 ? 1.7 : 1.0;
                    couleur = lerp(couleur, _EncreDesCotes.rgb, 0.7 * Trait(px, trait + 1.3)); couleur = lerp(couleur, _CouleurDesCercles.rgb, (k == 0 ? 1.0 : 0.85) * Trait(px, trait));
                }
                return half4(couleur, 1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly" Tags { "LightMode" = "DepthOnly" }
            Cull Off ZWrite On ColorMask R
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vert
            #pragma fragment Profondeur
            half Profondeur(V i) : SV_Target { return i.clip.z; }
            ENDHLSL
        }
    }
}
