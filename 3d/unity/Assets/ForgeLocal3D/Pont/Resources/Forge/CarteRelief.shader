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
            // Sur la feuille de papier, en pixels en deçà d'une frontière : jusqu'où le lavis de son pays se resserre, et le filet qui la double.
            static const float LAVIS_AU_BORD_PX = 30.0, FILET_DU_LISERE_PX = 4.6;
            // Les lignes d'eau de la feuille, en pixels du rivage, et leur force.
            static const float3 EAUX_PX = float3(3.4, 7.2, 11.6), EAUX_DE_LA_FEUILLE = float3(0.62, 0.42, 0.24);
            static const float FRONTIERE_KM = 0.3, FRONTIERE_PX = 1.0, FRONTIERE_MAX_PX = 1.15, COTE_KM = 0.18, COTE_PX = 0.7, COTE_MAX_PX = 1.4, BORD_PX = 0.5;
            // Le bord des lieux : sa force de près, et les km par pixel où il commence à s'effacer, puis a disparu.
            static const float BORD_PRES = 0.32, BORD_PRES_KM = 0.35, BORD_LOIN_KM = 1.4;
            // Les lignes d'eau, en km du rivage, et ce que chacune couvre de la mer ; elles s'effacent quand un pixel
            // dépasse le km, où elles se toucheraient.
            static const float3 EAUX_KM = float3(2.5, 5.5, 9.0), EAUX = float3(0.34, 0.22, 0.12);

            // Ce que couvre le bord d'encre de la marque. La bande du pays désigné, en pixels, en deçà de sa frontière.
            static const float ENCRE_DE_LA_MARQUE = 0.75, BANDE_PX = 4.0;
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
            // La teinte d'un lieu posée sur la terre. Sur la carte politique, un voile qui la laisse voir, plus fort quand la vue monte. Un mode qui se lit par ses
            // teintes la couvre toute : il n'en reste que les ombres du relief, et des bois, des champs et des neiges une trace trop pâle pour passer pour un autre nombre. Cette
            // trace s'éteint de près, où les raies des labours se liraient comme des courbes de niveau : en km par pixel, où elle commence et où elle est entière.
            static const float2 TRACE_KM = float2(0.035, 0.09);
            static const float VOILE_D_UN_PAYS = 0.36, RELIEF_SOUS_UN_NOMBRE = 0.7, DESSIN_SOUS_UN_NOMBRE = 0.12;
            float3 SousUnNombre(float3 teinte, float3 terre, float3 lumiere)
            {
                const float3 CLARTE = float3(0.3, 0.59, 0.11); float dessin = clamp(dot(terre, CLARTE) / max(TERRE_ORDINAIRE * dot(lumiere, CLARTE), 1e-4), 0.4, 1.6) - 1.0;
                return teinte * lerp(float3(1, 1, 1), lumiere, RELIEF_SOUS_UN_NOMBRE) * (1.0 + DESSIN_SOUS_UN_NOMBRE * smoothstep(TRACE_KM.x, TRACE_KM.y, _TerreVue.x) * dessin);
            }
            float3 Teindre(float4 laCase, float3 terre, float3 lumiere)
            {
                bool eclat = laCase.a < 0.95; float voile = eclat ? LAVE_D_ECLAT * (1.0 + 0.6 * _TerreVue.w) : VOILE_D_UN_PAYS * _TerreVue.w;
                float3 voilee = lerp(terre, Laver(laCase.rgb, terre), voile), couverte = lerp(terre, SousUnNombre(laCase.rgb, terre, lumiere), eclat ? COUVRE_D_ECLAT : 1.0); return lerp(lerp(voilee, couverte, _TeinteToujours), terre, _TerreSeule);
            }
            // La même sur la feuille de papier : un lavis d'aquarelle sur un relief estompé, ou la teinte même pour un mode qui se lit par elle.
            float3 SurLaFeuille(float4 laCase, float3 papier, float grain, float3 lumiere)
            {
                float3 lavis = Lavis(papier, laCase.rgb, (laCase.a < 0.95 ? LAVIS_D_UN_ECLAT : LAVIS_D_UN_PAYS) * (1.0 + 0.5 * grain)); return Estomper(lerp(lavis, laCase.rgb * (1.0 + 0.10 * grain), _TeinteToujours), lumiere, 0.5);
            }
            float3 Peindre(float4 laCase, float3 terre, float3 lumiere, float3 papier, float grain)
            {
                if (_TerreFeuille.x <= 0.0) return Teindre(laCase, terre, lumiere); float3 dessinee = SurLaFeuille(laCase, papier, grain, lumiere); return _TerreFeuille.x >= 1.0 ? dessinee : lerp(Teindre(laCase, terre, lumiere), dessinee, _TerreFeuille.x);
            }
            // La mer de la feuille : un lavis bleu-vert, serré au rivage et plus clair au large, où courent les rhumbs. De chaque rose partent trente-deux vents : les
            // huit premiers à l'encre, les huit demis en vert, les seize quarts en rouge.
            #define BLEU_DE_LA_MER TEINTE(98, 130, 138)
            #define ENCRE_DE_LA_MER TEINTE(70, 98, 106)
            float4 _TerreRoses[6]; // leur place en km, d'où partent leurs traits, et 1 pour en montrer les quarts
            // Elle est plus unie que la terre : ses taches s'y liraient comme des hauts-fonds.
            float3 MerDePapier(float2 km, float kmParPixel, float3 papier, float grain, float auLarge)
            {
                papier = lerp(_TerrePapier.rgb * PAPIER_NU, papier, 0.4); grain *= 0.45;
                float3 c = Lavis(papier, BLEU_DE_LA_MER, lerp(1.25, 0.85, pow(saturate(auLarge), 0.6)) * (1.0 + 0.32 * grain));
                for (int r = 0; r < 6; r++)
                {
                    float2 v = km - _TerreRoses[r].xy; float loin = length(v); if (loin < _TerreRoses[r].z) continue; float quart = 0.19635, a = atan2(v.y, v.x) / quart, rang = round(a), sorte = fmod(abs(rang), 4.0); if (sorte % 2.0 > 0.5 && _TerreRoses[r].w < 0.5) continue;
                    float ecart = loin * abs(sin((a - rang) * quart)) / kmParPixel, trait = saturate(1.05 - ecart) * smoothstep(3.0, 9.0, loin * quart / kmParPixel); c = lerp(c, sorte < 0.5 ? TEINTE(64, 54, 44) : sorte > 1.5 && sorte < 2.5 ? TEINTE(62, 96, 72) : TEINTE(146, 74, 58), trait * (sorte < 0.5 ? 0.30 : 0.22) * (0.8 + 0.8 * grain));
                }
                return c;
            }

            // ---------- La terre de près ----------
            // L'année du blé : de 0 à 1 à partir de ce jour, en tant de jours.
            float Depuis(float jour, float debut, float duree) { return smoothstep(debut, debut + duree, jour); }
            // Les trois soles d'un finage, au fil de l'année : le blé d'hiver, le blé de mars, la jachère.
            float3 Sole(float sole, float jour)
            {
                const float3 TENDRE = TEINTE(122, 134, 76), VERT = TEINTE(110, 128, 62), OR = TEINTE(200, 172, 106), CHAUME = TEINTE(186, 167, 122), LABOUR = TEINTE(126, 101, 75), FRICHE = TEINTE(140, 138, 92);
                float3 c;
                if (sole < 1.0) { c = lerp(TENDRE, VERT, Depuis(jour, 80, 40)); c = lerp(c, OR, Depuis(jour, 152, 38)); c = lerp(c, CHAUME, Depuis(jour, 212, 22)); c = lerp(c, LABOUR, Depuis(jour, 256, 22)); return lerp(c, TENDRE, Depuis(jour, 304, 40)); }
                if (sole < 2.0) { c = lerp(LABOUR, TENDRE, Depuis(jour, 92, 32)); c = lerp(c, VERT, Depuis(jour, 126, 26)); c = lerp(c, OR * 0.93, Depuis(jour, 168, 38)); c = lerp(c, CHAUME, Depuis(jour, 226, 22)); return lerp(c, LABOUR, Depuis(jour, 300, 40)); }
                c = lerp(FRICHE * 0.9, TENDRE, Depuis(jour, 95, 30)); c = lerp(c, LABOUR * 1.12, Depuis(jour, 160, 24)); c = lerp(c, FRICHE, Depuis(jour, 205, 40)); return lerp(c, LABOUR, Depuis(jour, 262, 24));
            }
            // Les champs d'un finage : à chaque quartier sa sole, sa vigne ou ses arbres ; à chaque lanière son grain, son avance et parfois autre chose que ses voisines.
            float3 LesChamps(float2 km, SolIci sol, float kmParPixel, float jour, float3 temps, float3 herbe, float4 fins, out float2 rides)
            {
                float3 moyenne = (Sole(0.5, jour) + Sole(1.5, jour) + Sole(2.5, jour)) / 3.0; rides = 0; if (sol.quartiers <= 0.0) return moyenne;
                Parcelle q = sol.parcelle; int culture = Culture(q, temps); float h = q.hasard, ete = smoothstep(108.0, 145.0, jour) * (1.0 - smoothstep(298.0, 318.0, jour)), nette = sol.finesse * saturate((q.large / kmParPixel - 1.5) / 2.0); float2 travers = float2(-q.sens.y, q.sens.x), suivi = float2(dot(km, q.sens), dot(km, travers)); float3 c;
                if (culture == 2) c = herbe * lerp(float3(1, 1, 1), float3(1.16, 1.02, 0.82), saturate((temps.y - 11.5) / 2.0));
                else if (culture == 1)
                {
                    // Des rangs de ceps sur une terre claire.
                    float3 terre = lerp(TEINTE(160, 138, 104), TEINTE(176, 152, 116), fins.g), cep = lerp(TEINTE(112, 90, 66), lerp(TEINTE(102, 120, 58), TEINTE(166, 112, 54), smoothstep(262.0, 290.0, jour)), ete); float pas = 0.085, t = abs(frac(suivi.y / pas) - 0.5) * 2.0, flou = 2.0 * kmParPixel / pas;
                    c = lerp(terre, cep, lerp(smoothstep(0.42 - flou, 0.42 + flou, t), 0.56, saturate(flou * 0.9)));
                }
                else
                {
                    float sole = 3.0 * Hasard(float2(q.cle, 7.5)), autre = h > 0.86 ? 3.0 * frac(h * 41.3) : sole; float3 commune = Sole(sole, jour + 6.0 * (Hasard(float2(q.cle, 19.5)) - 0.5)), mienne = Sole(autre, jour + 16.0 * (frac(h * 17.7) - 0.5));
                    // Quelques lanières de fèves, de pois ou de chanvre.
                    if (h < 0.075) mienne = lerp(mienne, TEINTE(104, 122, 68), ete); c = lerp(commune, mienne, nette);
                }
                c *= lerp(1.0, lerp(0.86, 1.13, frac(h * 7.31)), nette) * lerp(0.93, 1.07, Hasard(float2(q.cle, 3.5)));
                // Labourée toujours vers son milieu, une lanière fait un dos entre deux raies ; l'herbe tient à ses bouts.
                float bombe = 2.0 * q.enTravers - 1.0; c *= 1.0 - 0.24 * nette * smoothstep(0.5, 1.0, abs(bombe)); rides = travers * bombe * abs(bombe) * -0.11 * nette;
                float auBout = min(q.auLong, 1.0 - q.auLong) * q.longue; c = lerp(c, herbe * 0.95, 0.6 * nette * (1.0 - smoothstep(0.018, 0.018 + max(0.02, kmParPixel), auBout)));
                c *= lerp(float3(1, 1, 1), Grain(LABOUR, suivi, 4.1, kmParPixel), 0.5); return lerp(moyenne, c, sol.quartiers);
            }
            // Le bord d'un quartier : le talus d'une haie, un chemin clair, ou une simple bande d'herbe. `force` : ce qu'il couvre.
            float3 LeBord(Parcelle q, float haies, float3 herbe, float4 fins, float kmParPixel, out float force)
            {
                bool haie = q.haie < haies, chemin = !haie && q.haie > 0.60; float demi = (haie ? 0.050 : chemin ? 0.026 : 0.030) * lerp(0.75, 1.25, fins.b);
                force = (haie ? 0.80 : chemin ? 0.62 : 0.30) * saturate(2.4 * demi / kmParPixel) * lerp(1.0, 0.45, smoothstep(0.05, 0.12, kmParPixel)) * (1.0 - smoothstep(demi, demi + max(0.02, kmParPixel), q.auBord)); return haie ? TEINTE(80, 92, 52) * (0.75 + 0.5 * fins.g) : chemin ? TEINTE(176, 156, 120) * (0.9 + 0.2 * fins.r) : herbe;
            }
            // La couleur du sol d'une place, sans la lumière ; et la pente que sa matière y ajoute. `arete` : de -1 au fond d'un ravin à 1 sur une arête.
            float3 LaTerre(float2 km, float2 uv, float h, float2 pente, float arete, float kmParPixel, float eauKm, out float2 rides)
            {
                float raide = length(pente), jourDeLAn = _TerreDate.w; float3 temps = Temps(uv, h); float pluie = temps.z; rides = 0;
                Place ici = NoterIci(km, uv, h, raide, pluie, eauKm, kmParPixel); float4 courts = ici.courts, fins = ici.fins; float4 flou = max(float4(0.03, 0.012, 0.02, 0.03), 0.7 * float4(fwidth(ici.notes.sec), fwidth(ici.notes.ecart), fwidth(ici.notes.herbe), fwidth(ici.notes.nu)));
                // La roche perce sur les arêtes, et l'herbe descend dans les creux.
                ici.notes.nu += 0.11 * arete; SolIci sol = Couvrir(km, uv, ici, pluie, eauKm, kmParPixel, flou); Couvert c = sol.couvert; Parcelle q = sol.parcelle;
                // Là où l'année est plus chaude, elle avance ; au froid, elle retarde.
                float jour = fmod(jourDeLAn + clamp((temps.y - 10.8) * 6.0, -40.0, 60.0) + 365.0, 365.0), ete = smoothstep(105.0, 150.0, jour) * (1.0 - smoothstep(268.0, 312.0, jour));
                float sec = saturate((0.62 - pluie) / 0.3) * smoothstep(150.0, 200.0, jour) * (1.0 - smoothstep(290.0, 330.0, jour)), aride = saturate((0.34 - pluie) / 0.2), desert = saturate((0.17 - pluie) / 0.09);
                // L'herbe : plus verte au bord de l'eau et dans les fonds, plus jaune sur ce qui sèche ; d'un clos à l'autre, fauchée ou non.
                float frais = saturate(1.0 - eauKm / 1.4) * (1.0 - aride); float3 herbe = lerp(TEINTE(136, 129, 90), TEINTE(120, 131, 74), ete); herbe = lerp(herbe, TEINTE(172, 158, 102), 0.75 * sec * (1.0 - 0.6 * frais)); herbe = lerp(herbe, lerp(TEINTE(124, 122, 78), TEINTE(98, 122, 62), ete), 0.55 * frais);
                herbe *= 0.84 + 0.32 * fins.r; float3 couleur = 0;
                if (c.champs > 0.004) { float2 r; couleur += c.champs * LesChamps(km, sol, kmParPixel, jour, temps, herbe, fins, r); rides += c.champs * r; }
                if (c.pres > 0.004)
                {
                    float clos = Hasard(float2(q.cle, 23.5)); float3 pres = herbe * lerp(float3(1, 1, 1), lerp(float3(0.90, 0.96, 0.92), float3(1.17, 1.08, 0.90), clos), sol.quartiers);
                    couleur += c.pres * pres * lerp(float3(1, 1, 1), Grain(PRE, km, 6.1, kmParPixel), 0.7);
                }
                if (sol.quartiers > 0.0 && c.champs + c.pres > 0.004) { float force; float3 bord = LeBord(q, PartDesHaies(pluie, temps.y), herbe * 0.94, fins, kmParPixel, force); couleur = lerp(couleur, bord * (c.champs + c.pres), force * saturate(c.champs + c.pres) * sol.quartiers); }
                if (c.bois > 0.004)
                {
                    float3 feuillus = lerp(TEINTE(104, 90, 72), TEINTE(94, 114, 60), smoothstep(98.0, 132.0, jour)); feuillus = lerp(feuillus, TEINTE(70, 86, 48), smoothstep(135.0, 175.0, jour));
                    feuillus = lerp(feuillus, TEINTE(138, 108, 66), smoothstep(262.0, 292.0, jour)); feuillus = lerp(feuillus, TEINTE(104, 90, 72), smoothstep(306.0, 334.0, jour));
                    float froid = saturate((8.2 - temps.y) / 3.5 + 0.5 * (courts.g - 0.5)); float3 bois = lerp(feuillus, TEINTE(52, 65, 47), froid); bois = lerp(bois, TEINTE(96, 96, 62), 0.6 * saturate((0.62 - pluie) / 0.3)); bois = lerp(bois, lerp(TEINTE(132, 128, 78), TEINTE(164, 148, 98), sec), 0.85 * Clairiere(temps));
                    couleur += c.bois * bois * (0.66 + 0.5 * fins.g * (0.6 + 0.8 * fins.b)) * lerp(float3(1, 1, 1), Grain(SOUS_BOIS, km, 4.3, kmParPixel), 0.5);
                }
                if (c.landes > 0.004)
                {
                    float alpin = saturate((5.0 - temps.y) / 3.0); float3 landes = lerp(TEINTE(144, 127, 92), TEINTE(136, 131, 82), ete); landes = lerp(landes, lerp(TEINTE(148, 137, 100), TEINTE(124, 133, 80), ete), alpin);
                    // La bruyère rosit une lande à la fin de l'été.
                    landes = lerp(landes, TEINTE(136, 112, 106), 0.5 * smoothstep(0.52, 0.68, courts.r) * smoothstep(0.35, 0.6, fins.g) * (1.0 - alpin) * saturate((pluie - 0.5) / 0.2) * lerp(0.4, 1.0, smoothstep(195.0, 225.0, jour) * (1.0 - smoothstep(262.0, 285.0, jour))));
                    landes = lerp(landes, TEINTE(184, 164, 116), 0.7 * sec); landes = lerp(landes, TEINTE(198, 174, 128), aride); landes = lerp(landes, TEINTE(216, 188, 138), desert);
                    if (aride > 0.0)
                    {
                        // Rien n'y cache le sol : ses dessins ont trois tailles et trois sens, pour qu'aucun ne revienne en rangées, et le plus fin s'éteint de loin.
                        float4 moyens = BruitA(float2(0.80 * km.x - 0.60 * km.y, 0.60 * km.x + 0.80 * km.y) + 17.0, 41.0, NiveauDuBruit(41.0, kmParPixel)), grands = BruitA(float2(0.28 * km.x + 0.96 * km.y, 0.28 * km.y - 0.96 * km.x) + 71.0, 187.0, NiveauDuBruit(187.0, kmParPixel));
                        fins = lerp(fins, 0.5, aride * smoothstep(0.05, 0.15, kmParPixel)); float taches = 0.45 * courts.b + 0.55 * moyens.b + 0.16 * (fins.g - 0.5);
                        // De grandes étendues de pierrailles sombres, rongées à leurs bords ; des fonds clairs où l'eau a séché ; au plus sec, des dunes couchées en travers du vent.
                        landes = lerp(landes, lerp(TEINTE(162, 134, 102), TEINTE(188, 158, 116), moyens.r), 0.72 * aride * smoothstep(0.0, 0.16, taches - lerp(0.88, 0.30, smoothstep(0.2, 0.8, grands.g))));
                        landes = lerp(landes, TEINTE(230, 212, 172), 0.6 * aride * smoothstep(0.70, 0.88, grands.b + 0.30 * (moyens.a - 0.5)) * smoothstep(0.07, 0.02, raide));
                        float erg = desert * smoothstep(0.50, 0.62, ici.longs.g + 0.12 * (courts.r - 0.5)) * smoothstep(0.10, 0.03, raide) * (1.0 - smoothstep(0.10, 0.28, kmParPixel));
                        if (erg > 0.0) { float t = frac(dot(km, float2(0.86, 0.5)) / 1.25 + 2.6 * courts.r + 0.30 * fins.b), dos = t < 0.72 ? t / 0.72 : (1.0 - t) / 0.28; landes = lerp(landes, TEINTE(222, 192, 140) * (t < 0.72 ? lerp(0.98, 1.12, dos) : lerp(0.66, 0.86, 1.0 - dos)), 0.9 * erg); }
                    }
                    couleur += c.landes * landes * lerp(0.80 + 0.40 * fins.b, 0.92 + 0.16 * fins.b, aride) * lerp(float3(1, 1, 1), Grain(HERBE_SECHE, km, 7.3, kmParPixel), 0.6);
                }
                if (c.marais > 0.004)
                {
                    float bas = fins.a + 0.35 * (BruitA(km, 1.9, NiveauDuBruit(1.9, kmParPixel)).g - 0.5), mare = smoothstep(0.60, 0.63, bas); float3 marais = lerp(lerp(TEINTE(130, 122, 80), TEINTE(104, 114, 66), ete), lerp(TEINTE(122, 112, 74), TEINTE(84, 100, 54), ete), smoothstep(0.44, 0.60, bas)); marais = lerp(marais, TEINTE(62, 84, 86), 0.88 * mare);
                    couleur += c.marais * marais * (0.86 + 0.28 * fins.g) * lerp(float3(1, 1, 1), Grain(PRE, km, 5.1, kmParPixel), 0.6);
                }
                if (c.roche > 0.004)
                {
                    // Sous la limite des arbres, la roche ne perce que par bancs dans l'herbe rase ; plus haut, elle est nue, et l'éboulis coule dans les ravins.
                    float nue = max(saturate((0.6 - temps.y + 2.2 * (courts.r - 0.5)) / 2.6), max(aride, smoothstep(0.26, 0.52, raide + 0.20 * arete + 0.10 * (fins.a - 0.5))));
                    float douce = saturate((temps.y - 5.0) / 3.5); float3 pierre = lerp(lerp(lerp(TEINTE(118, 112, 106), TEINTE(158, 150, 138), saturate(0.5 + 0.8 * arete)), TEINTE(154, 142, 118), 0.7 * douce), TEINTE(180, 152, 118), aride), rase = lerp(TEINTE(152, 142, 106), lerp(TEINTE(118, 134, 78), TEINTE(142, 140, 96), smoothstep(2.6, 0.2, temps.y)), ete); rase = lerp(rase, lerp(TEINTE(140, 132, 84), TEINTE(180, 160, 112), sec), douce); pierre = lerp(pierre, lerp(TEINTE(146, 138, 128), TEINTE(196, 168, 130), aride), 0.6 * smoothstep(0.15, 0.7, -arete) * smoothstep(0.42, 0.6, fins.r));
                    float3 roche = lerp(lerp(rase, pierre, 0.10 + 0.6 * smoothstep(0.55, 0.8, fins.a + 0.3 * arete)), pierre, nue) * (0.82 + 0.36 * lerp(fins.r, courts.a, 0.4));
                    // La falaise de Chambéry tire sur le mauve et l'ocre : on n'en garde presque que les clairs et les sombres.
                    float3 grainDeRoche = Grain(FALAISE, km, 9.0, kmParPixel); grainDeRoche = lerp(dot(grainDeRoche, float3(0.3, 0.59, 0.11)).xxx, grainDeRoche, 0.3);
                    couleur += c.roche * roche * lerp(float3(1, 1, 1), grainDeRoche, 0.85); rides += c.roche * lerp(0.35, 1.0, nue) * (0.42 * Rides(FALAISE, km, 9.0, kmParPixel) + 0.3 * Rides(ROCHER, km, 3.7, kmParPixel));
                }
                // De loin, un champ et un bois tiennent dans un pixel : la terre se fond dans sa teinte moyenne, et ne sème plus de taches sous la couleur des pays.
                couleur = lerp(couleur, lerp(lerp(TEINTE(138, 136, 88), TEINTE(196, 176, 126), aride), TEINTE(214, 188, 138), desert), lerp(smoothstep(FOND_PRES_KM, FOND_LOIN_KM, kmParPixel), 1.0, 0.85 * _TeinteToujours));
                // La neige : là où il gèle ce jour, moins sur ce qui est raide et sur les arêtes que le vent balaie ; et toute l'année là où même l'année gèle.
                float grain = 2.4 * (courts.b - 0.5) + 1.8 * (fins.a - 0.5) + 1.5 * arete, tient = smoothstep(1.3, 0.5, raide);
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
            float Cretes(float2 km, float kmParPixel, float risees)
            {
                float2 v = float2(dot(km, float2(0.45, 0.89)) + 0.02 * _Time.y, 0.26 * dot(km, float2(-0.89, 0.45))); float4 onde = BruitA(v, 6.7, NiveauDuBruit(6.7, kmParPixel)), rompt = BruitA(km + 3.1, 9.3, NiveauDuBruit(9.3, kmParPixel));
                float ecart = abs(onde.r - onde.a) + abs(onde.g - 0.5) * 0.10; return 0.34 * (1.0 - smoothstep(0.004, 0.030, ecart)) * smoothstep(0.50, 0.68, rompt.g + 0.3 * risees) * (1.0 - smoothstep(0.10, 0.22, kmParPixel));
            }
            // Une eau vue de près : claire et verte à ses bords, où le fond se devine, sombre en son milieu ; le vent y passe par risées larges et douces, et des
            // rides fines, étirées en travers de lui, y accrochent le jour. De plus haut, un aplat. `fond` va de 0 à la rive à 1 au plus profond ; `moutons`, à 1,
            // y lève les crêtes du large : de longs traits minces, rompus, en travers du vent.
            float3 Rider(float3 eau, float fond, float houle, float moutons, float2 km, float kmParPixel, float pres)
            {
                if (pres <= 0.0) return eau;
                float2 un = float2(dot(km, float2(0.55, 0.83)) + 0.012 * _Time.y, 0.62 * dot(km, float2(-0.83, 0.55))), deux = float2(dot(km, float2(-0.38, 0.92)) - 0.009 * _Time.y, 0.56 * dot(km, float2(-0.92, -0.38)));
                float risees = BruitA(km + 0.03 * _Time.y, 29.0, 2.0).g - 0.5, rides = Fines(un, 7.3, kmParPixel).x + Fines(deux, 5.1, kmParPixel).x;
                float3 profonde = lerp(float3(1.34, 1.26, 1.02), float3(0.60, 0.72, 0.80), fond) * (1.0 + 0.16 * risees + houle * rides); return eau * lerp(float3(1, 1, 1), profonde, pres) + pres * TEINTE(140, 156, 160) * (0.4 * saturate(houle * rides - 0.12) + moutons * Cretes(km, kmParPixel, risees));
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
                float trace = 1.0 - _TerreSeule, toujours = _TeinteToujours * trace, feuille = _TerreFeuille.x, reste = 1.0 - feuille;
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

                // Le relief et ses ravins ; sa pente dessinée croît quand la vue s'éloigne et le lisse.
                float2 pente; float arete, h = Relief(km, kmParPixel, pente, arete), pres = 1.0 - smoothstep(0.12, 0.42, kmParPixel);
                float2 rives = AuxRives(uv); float demi = 0.0, auCours = _TerreEtat.y > 0.5 ? AuCours(km, 0.0, demi) : 1e3, demiDuCours = demi;
                float3 nue = TEINTE(150, 144, 104); float2 pentePeinte = pente, rides = 0; if (terreIci && reste > 0.0 && _TerreEtat.x > 0.5) nue = LaTerre(km, uv, h, pente, arete, kmParPixel, rives.y, rides);
                // Entre les maisons d'un bourg, l'herbe est rase et usée par plaques.
                float4 leBourg = _TerreBourgs[(uint)leNumero]; float coeur = _TerreButtes[(uint)leNumero].w * _TerreBourg.x;
                if (coeur > 0.0 && _TerreBourg.y > 0.0)
                {
                    // De plus haut, le hasard d'un si petit tour se répéterait en trame : un plus large le relaie.
                    float4 bosses = lerp(BruitA(km, 1.7, NiveauDuBruit(1.7, kmParPixel)), BruitA(km, 8.3, NiveauDuBruit(8.3, kmParPixel)), smoothstep(0.03, 0.10, kmParPixel)); float rase = (1.0 - smoothstep(coeur - 0.5, coeur + 0.1, length(km - leBourg.xy) + 0.9 * (bosses.g - 0.5))) * _TerreBourg.y;
                    if (rase > 0.0) nue = lerp(nue, lerp(TEINTE(128, 130, 80), TEINTE(152, 136, 104), smoothstep(0.46, 0.70, bosses.r + 0.4 * (0.5 - saturate((coeur - length(km - leBourg.xy)) / max(coeur, 0.1))))), rase * lerp(0.22, 0.58, bosses.b) * (1.0 - smoothstep(1.2, -1.8, Temps(uv, h).x)));
                }
                float seche = _TerreEtat.x > 0.5 ? saturate((0.34 - Climat(uv, _TerreEtat.w)) / 0.2) : 1.0; nue *= 1.0 + 0.42 * lerp(1.0, lerp(0.45, 0.10, smoothstep(0.05, 0.15, kmParPixel)), seche) * Fines(km, 5.9, kmParPixel).x;
                pentePeinte += rides * (1.0 - smoothstep(0.3, 0.9, kmParPixel)) * (1.0 - _TeinteToujours);
                float3 lumiere = LumiereDuSol(km, h, pentePeinte, arete, kmParPixel);

                // Toute eau proche d'une terre a la couleur des rivières et des lacs ; sous un mode qui se lit par ses teintes, celle que l'interface donne au rivage.
                float auLarge = _TerreLoin.Sample(sampler_LinearClamp, uv).x; float3 douce = lerp(lerp(_Rivage.rgb, TEINTE(84, 114, 118), 0.85), _Rivage.rgb, toujours), mer = lerp(douce, _Mer.rgb, auLarge);
                // Hors de la carte, le papier : la grille dit de 0 à 1 où l'on est autour de la coupe, à mi-chemin sur elle, et la mer
                // s'y fond sans marche ; plus loin, le papier fonce à peine.
                // L'estompe vaut 1 de part et d'autre de la coupe : un pixel que la grille des lieux, plus fine, donne à la mer
                // contre la coupe y prend aussi le papier, au lieu d'y tirer un pointillé de rivage.
                float estompe = smoothstep(0.0, 1.0, SAMPLE_TEXTURE2D(_Estompe, sampler_LinearClamp, uv).r);
                float2 auDela = SAMPLE_TEXTURE2D(_HorsCarte, sampler_LinearClamp, uv).rg; float hors = max(smoothstep(0.0, 1.0, auDela.r), estompe);
                for (k = 0; k < 4; k++) s[k] = cote[k] * (numero[k] != 0 ? 1.0 : -1.0);
                Lecture aLaCote = Lire(s, poids, f, dx, dy);
                if (aLaCote.px < 1.0) {
                    mer = Rider(mer, 0.85 * smoothstep(0.0, 3.4, -aLaCote.km), 0.26, smoothstep(1.0, 3.0, -aLaCote.km), km, kmParPixel, pres);
                    // Au rivage, la vague blanchit et se retire.
                    float4 vagues = BruitA(km, 2.9, NiveauDuBruit(2.9, kmParPixel)); float lame = abs(aLaCote.km + 0.07 + 0.05 * sin(0.5 * _Time.y + 12.0 * vagues.r));
                    mer = lerp(mer, TEINTE(206, 214, 210), 0.55 * pres * smoothstep(0.30, 0.62, vagues.g) * (1.0 - smoothstep(0.012, 0.045 + 0.7 * kmParPixel, lame)));
                }
                float grain = 0.0; float3 papier = _Papier.rgb; if (feuille > 0.0 || hors > 0.0) papier = Papier(km, kmParPixel, grain);
                float3 lavisDeMer = feuille > 0.0 && (!terre || voisine || rives.x < 2.0 * kmParPixel) ? MerDePapier(km, kmParPixel, papier, grain, auLarge) : mer; mer = lerp(mer, lavisDeMer, feuille);
                mer = lerp(mer, lerp(papier, _Mer.rgb, PAPIER_AU_LARGE * (1.0 - auDela.g)), hors);

                // La terre nue, puis ses eaux douces : un cours plus fin qu'un pixel s'efface au lieu de papilloter.
                float3 paysage = mer, onde = douce; float mouille = 0.0;
                if (terreIci)
                {
                    paysage = nue * lumiere;
                    float mince = max(0.62 * kmParPixel, 0.0), cours = _TerreEtat.y > 0.5 ? AuCours(km, mince, demi) : 1e3, visible = smoothstep(0.10, 0.34, demi / kmParPixel);
                    // Une rive n'est pas droite ; elle a sa grève de sable et de galets, là où l'eau se retire, et son bord mouillé.
                    float4 bosses = BruitA(km + 9.1, 2.3, NiveauDuBruit(2.3, kmParPixel)); cours += pres * min(0.30 * demi, 0.10) * 2.0 * (bosses.r - 0.5); float bordDeLac = rives.x + pres * 0.10 * (bosses.r - 0.5), greveKm = 0.03 + 0.42 * demi;
                    float greve = pres * max(visible * (1.0 - smoothstep(0.4 * greveKm, greveKm, cours + 0.8 * greveKm * (bosses.g - 0.45))), max(0.8 * (1.0 - smoothstep(0.03, 0.10, bordDeLac + 0.12 * (bosses.g - 0.4))), 0.95 * (1.0 - smoothstep(0.06, 0.22, aLaCote.km + 0.22 * (bosses.g - 0.4)))));
                    paysage = lerp(paysage, lerp(TEINTE(178, 166, 138), TEINTE(150, 143, 126), bosses.b) * lumiere, 0.78 * greve); paysage *= 1.0 - 0.42 * pres * max(visible * (1.0 - smoothstep(0.0, 0.045, cours)), 1.0 - smoothstep(0.0, 0.05, bordDeLac));
                    float rive = saturate(0.5 - cours / kmParPixel) * visible, lac = saturate(0.5 - bordDeLac / kmParPixel);
                    mouille = max(rive, lac); onde = douce * (0.88 + 0.12 * lumiere.g);
                    if (mouille > 0.0) onde = Rider(onde, max(0.85 * smoothstep(0.0, 0.9, -cours / max(demi, 1e-3)) * smoothstep(-0.40, 0.0, bordDeLac), smoothstep(0.0, 1.3, -bordDeLac)), 0.5, 0.0, km, kmParPixel, pres * smoothstep(0.8, 2.5, max(demi, -rives.x) / kmParPixel));
                    paysage = lerp(paysage, onde, mouille);
                }

                // La teinte du lieu, fondue sur un pixel dans celle d'en face ; un lieu sans teinte rend la mer.
                float3 couleur = terre ? Peindre(teinte[ici], paysage, lumiere, papier, grain) : mer;
                if (voisine)
                {
                    // La terre d'en face, estompée comme elle le sera chez elle : contre la coupe, la mer n'en tire pas un liseré.
                    float3 autre = teinte[enFace].a > 0.5 ? lerp(Peindre(teinte[enFace], paysage, lumiere, papier, grain), papier, estompe) : mer;
                    couleur = lerp(autre, couleur, saturate(0.5 + auBord.px));
                }
                couleur = lerp(couleur, onde, mouille * EAU_SUR_TEINTE * max(_TerreVue.w, toujours) * reste);
                // Sur la feuille, la neige est une gouache blanche qui laisse deviner le pays ; un cours d'eau est un trait de plume, un fleuve deux rives et leur lavis, un lac un lavis cerné d'encre ; les moindres ruisseaux ne s'y dessinent pas.
                if (terre && feuille > 0.0)
                {
                    if (_TerreEtat.x > 0.5) { float3 temps = Temps(uv, h); temps.x += 2.2 * grain; couleur = lerp(couleur, NEIGE_DE_LA_FEUILLE * (0.90 + 0.10 * lumiere) * (1.0 + 0.05 * grain), 0.62 * feuille * (1.0 - toujours) * NeigeDeLaFeuille(temps)); }
                    float plume = max(demiDuCours, clamp(1.6 * demiDuCours, 0.62 * kmParPixel, 2.3 * kmParPixel)), dedans = (plume - auCours - demiDuCours) / kmParPixel, dessine = smoothstep(0.05, 0.17, demiDuCours / kmParPixel), cours = saturate(0.5 + dedans) * dessine, lacPeint = saturate(0.5 - rives.x / kmParPixel);
                    couleur = lerp(couleur, ENCRE_DE_LA_MER, 0.85 * feuille * cours * (1.0 + 0.6 * grain)); couleur = lerp(couleur, lavisDeMer, feuille * max(lacPeint, dessine * saturate(dedans - 0.45))); couleur = lerp(couleur, _TerreEncre.rgb, 0.7 * feuille * Trait(abs(rives.x) / kmParPixel, 0.55));
                }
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
                float surTerre = terre ? 1.0 : 0.0;
                // Sur la terre nue, la bande porte la couleur du pays elle-même ; sur une terre teinte, celle de son liseré.
                float montree = surTerre * (c > 0 ? 1.0 : 0.0) * _ForceDesPays * _ForceDesLiseres * trace; float3 deLaBande = lerp(teinte[ici].a < 0.95 ? teinteDuPays : teinte[ici].rgb, teinteDuPays, toujours); float bande = lerp(BandeDuPays(aLaFrontiere.brute, kmParPixel), FORCE_DU_LISERE * saturate(1.0 - aLaFrontiere.brute / LargeurDuLisere(kmParPixel)), toujours);
                float3 peinte = deLaBande * lerp(float3(1, 1, 1), lumiere, 0.7), lavis = Laver(deLaBande, couleur);
                couleur = lerp(couleur, lerp(lavis, peinte, toujours), lerp(1.0, BANDE_SUR_L_EAU, mouille * (1.0 - toujours)) * bande * montree * reste);
                // Sur la feuille, le lavis se resserre contre la frontière, et un filet la double à la couleur du liseré.
                if (feuille > 0.0 && montree > 0.0)
                {
                    float px = aLaFrontiere.brute / kmParPixel, serre = saturate(1.0 - px / LAVIS_AU_BORD_PX); couleur *= lerp(float3(1, 1, 1), pow(max(Pigment(teinte[ici].a < 0.95 ? teinteDuPays : teinte[ici].rgb), 0.02), 1.15 * serre * serre * (1.0 + 0.8 * grain)), feuille * montree);
                    couleur = lerp(couleur, teinteDuPays, 0.72 * feuille * montree * Trait(abs(px - FILET_DU_LISERE_PX), 0.6) * (aLaFrontiere.brute < 0.96 * _PorteeDesFrontieres ? 1.0 : 0.0));
                }
                // Le bord entre deux lieux de terre, léger de près, effacé de loin.
                float entreTerres = voisine && teinte[enFace].a > 0.5 ? surTerre : 0.0;
                couleur = lerp(couleur, _EncreDesBords.rgb, trace * reste * entreTerres * BORD_PRES * (1.0 - mouille) * (1.0 - smoothstep(BORD_PRES_KM, BORD_LOIN_KM, kmParPixel)) * Trait(auBord.px, BORD_PX));
                float designe = _PaysDesigne > 0.5 && lePays == _PaysDesigne ? surTerre * trace : 0.0, encre = clamp(FRONTIERE_KM / kmParPixel, FRONTIERE_PX, FRONTIERE_MAX_PX) * (1.0 + 0.5 * feuille * grain);
                couleur = lerp(couleur, _EncreDesCotes.rgb, designe * ENCRE_DE_LA_MARQUE * Trait(aLaFrontiere.px, encre + BANDE_PX + BORD_DE_LA_MARQUE_PX));
                couleur = lerp(couleur, _CouleurDuPaysDesigne.rgb, designe * Trait(aLaFrontiere.px, encre + BANDE_PX));
                couleur = lerp(couleur, _EncreDesFrontieres.rgb, trace * surTerre * _EncreDesFrontieres.a * _ForceDesPays * Trait(aLaFrontiere.px, encre));
                // Près d'une coupe, la terre, son liseré et ses frontières s'effacent dans le papier d'au-delà : sur la coupe, c'est déjà lui.
                couleur = lerp(couleur, papier, surTerre * estompe);

                // La côte, et au large les lignes d'eau qui la suivent.
                float3 desLignes = abs(-aLaCote.brute - EAUX_KM) / aLaCote.pixel;
                // Ni lignes d'eau ni côte contre le papier : la coupe n'est pas un rivage, ni de son côté de mer, ni de son côté de terre estompée.
                float pasDeRivage = 1.0 - hors;
                float eaux = dot(EAUX, saturate(1.2 - desLignes)) * smoothstep(0.10, 0.24, kmParPixel) * (1.0 - smoothstep(0.6, 1.1, kmParPixel)) * pasDeRivage * reste;
                couleur = lerp(couleur, _EncreDesEaux.rgb, eaux);
                // Sur la feuille, elles suivent le rivage à écarts constants, de plus en plus légères.
                if (feuille > 0.0) couleur = lerp(couleur, ENCRE_DE_LA_MER, feuille * pasDeRivage * (1.0 - surTerre) * dot(EAUX_DE_LA_FEUILLE, saturate(1.05 - abs(-aLaCote.brute / kmParPixel - EAUX_PX))) * (-aLaCote.brute < 0.95 * _PorteeDesBords ? 1.0 : 0.0) * (1.0 + grain));
                // Là où un cours large se jette dans l'eau, le trait de la côte s'ouvre.
                float ouverte = saturate(0.5 - auCours / kmParPixel) * smoothstep(0.6, 1.6, demi / kmParPixel);
                couleur = lerp(couleur, _EncreDesCotes.rgb, _EncreDesCotes.a * pasDeRivage * (1.0 - ouverte) * lerp(1.0, 0.22, pres) * Trait(abs(aLaCote.px), clamp(COTE_KM / kmParPixel, COTE_PX, COTE_MAX_PX)));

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
                    float2 v = km - cercle.xy; float loin = length(v), auCercle = loin - RayonDuCercle(cercle, kmParPixel); float2 sens = v / max(loin, 1e-4);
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
