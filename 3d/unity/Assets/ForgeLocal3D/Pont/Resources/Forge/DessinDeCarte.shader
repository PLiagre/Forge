// Un dessin à la plume de la carte de papier (`DessinsDeCarte`) : un carré debout face à la caméra, dont le pied tient à une place de la terre. Cette
// place dit elle-même ce qu'elle porte : une alpe, un mont ou une colline d'après le vrai relief ; une futaie, un bosquet, des champs, une vigne, un troupeau, une
// lande, des dunes ou un marais d'après le couvert servi (`Terre.hlsl`). Puis chaque lieu servi dessine son village à sa vraie place. Le dessin cache ce qui est derrière
// lui sous le lavis de son pays, et prend la saison du jour. Les ornements de la mer viennent d'une liste.
Shader "Forge/DessinDeCarte"
{
    Properties
    {
        [NoScaleOffset] _Encres("Encre, ombre, clair, ce que le dessin cache", 2D) = "black" {}
        [NoScaleOffset] _Ornements("Ornements de la mer", 2D) = "black" {}
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry-8" }
        Cull Off ZWrite Off ZTest Always Blend One OneMinusSrcAlpha
        Pass
        {
            Name "Plume" Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Poser
            #pragma fragment Encrer
            #include "../../Shaders/Terre.hlsl"
            TEXTURE2D(_Encres); SAMPLER(sampler_Encres); TEXTURE2D(_Ornements); SAMPLER(sampler_Ornements);
            float4 _Dessins;        // l'écart des places au plus près, en km ; le niveau de la grille ; la part du passage au suivant ; ce que la feuille a pris de la carte
            float4 _DessinsCadre;   // la première place, la plus au nord ; le nombre de colonnes ; 1 pour les ornements de la mer, 2 pour les villages
            float4 _DessinsTaille;  // le côté d'une case en pixels ; ce que l'écart garde du nord au sud ; le nombre de places réservées
            float4 _DessinsCases;   // les colonnes et les rangées de la planche ; la hauteur du pied dans une case ; le côté d'une case, en texels
            float4 _Sortes[18]; // la première case, combien, et la première de ses jumelles d'hiver, 0 pour un dessin qui n'en a pas
            float4 _Reserves[128], _OrnementsDeMer[32];
            // Par numéro de lieu : la place de son village ; à combien de km est le plus proche de plus gros que lui, 0 sans village ; sa façon de bâtir et, en fraction, sa taille.
            StructuredBuffer<float4> _Villages;
            static const int ALPE = 0, MONT = 1, COLLINE = 2, FUTAIE = 3, BOSQUET = 4, SAPINS = 5, MELES = 6, MIDI = 7, PALMES = 8, DUNES = 9, MARAIS = 10, CHAMPS = 11, VIGNES = 12, VERGER = 13, TROUPEAU = 14, LANDE = 15, MOULIN = 16, VILLAGE = 17;
            // `dessin` : sa part, 1 pour un village ou un moulin, 1 pour un ornement, et ce que le papier reprend sous lui au lavis du pays. `fond` et `ombre` : `Teindre`.
            struct V { float4 clip : SV_POSITION; float2 uv : TEXCOORD0; float2 km : TEXCOORD1; nointerpolation float4 teinte : TEXCOORD2; nointerpolation float4 dessin : TEXCOORD3; nointerpolation float4 fond : TEXCOORD4; nointerpolation float4 ombre : TEXCOORD5; };

            // De combien une montagne s'efface plus tôt qu'un bois, en octaves de l'écart, et de combien elle est plus grande.
            static const float MONTS_PLUS_RARES = 0.62, MONTS_PLUS_GRANDS = 1.32;
            float Haut(float2 km, float niveau) { return AltitudeDeLoin(VersLeRelief(km), niveau); }

            // ---------- Les villages ----------
            // Un village se montre tant qu'aucun de plus gros n'est à moins de cet écart, en côtés d'une case ; l'écart grandit avec la vue, et de très loin il n'y en a plus.
            static const float ECART_DES_VILLAGES = 0.80, ECART_DE_LOIN = 2.1, VILLAGES_DE_KM = 170.0, VILLAGES_A_KM = 520.0, SANS_VILLAGE_KM = 700.0;
            float AuVillage(uint numero, out float4 v)
            {
                v = _Villages[numero]; if (v.z <= 0.0) return 0.0; float seuil = lerp(ECART_DES_VILLAGES, ECART_DE_LOIN, saturate((_TerreVue.y - VILLAGES_DE_KM) / (VILLAGES_A_KM - VILLAGES_DE_KM)));
                return smoothstep(seuil, 1.07 * seuil, v.z / (_TerreVue.x * _DessinsTaille.x)) * (1.0 - smoothstep(VILLAGES_A_KM, SANS_VILLAGE_KM, _TerreVue.y));
            }
            // Ce qu'une ville en miniature, déjà posée là, laisse d'un dessin au pied de cette place.
            float LoinDesVilles(float2 km)
            {
                float reste = 1.0; for (int r = 0; r < (int)_DessinsTaille.z; r++) { float4 e = _Reserves[r]; reste *= smoothstep(0.75, 1.25, length((km - e.xy) / _TerreVue.x + float2(0.0, 0.18 * _DessinsTaille.x)) / max(e.z, 1.0)); }
                return reste;
            }
            // Et ce que le village de ce lieu en laisse : `ampleur`, la hauteur du dessin en côtés d'une case.
            float LoinDuVillage(float2 km, uint numero, float ampleur)
            {
                float4 v; float vu = AuVillage(numero, v); if (vu <= 0.0) return 1.0; float cote = _DessinsTaille.x, taille = frac(v.w); float2 e = ((km - v.xy) / _TerreVue.x + float2(0.0, 0.5 * (ampleur - 0.34) * cote)) / (cote * float2(lerp(0.50, 0.66, taille) + 0.35 * max(ampleur - 0.5, 0.0), 0.5 * ampleur + lerp(0.14, 0.24, taille)));
                return 1.0 - vu * (1.0 - smoothstep(0.80, 1.0, length(e)));
            }

            // Ce qui reste d'un dessin dont le corps monterait sur un lac, ou sur une mer que la terre enferme : la plume laisse voir l'eau. Elle en lit la part sous des carreaux
            // grands comme `CARREAU` du dessin, qui se touchent de son pied à son sommet : une eau trop étroite pour se lire à cette hauteur n'en remplit pas assez.
            static const float CARREAU = 0.22;
            float LoinDesLacs(float2 km, float ampleur, bool mont)
            {
                float cote = _DessinsTaille.x * _TerreVue.x * (mont ? MONTS_PLUS_GRANDS : 1.0), l, h, eau = 0.0; _TerreFermees.GetDimensions(l, h); float niveau = log2(max(CARREAU * cote * _TerreCadre.z * l, 1.0));
                for (int k = 0; k < 12; k++)
                {
                    int rangee = k / 3; float demi = mont ? 0.38 - 0.10 * rangee : 0.24; float2 q = km + cote * float2((k % 3 - 1) * demi, ampleur * (0.13 + 0.23 * rangee));
                    eau = max(eau, _TerreFermees.SampleLevel(sampler_TrilinearClamp, VersLeCadre(q), niveau));
                }
                return 1.0 - smoothstep(0.16, 0.24, eau);
            }

            // ---------- Les saisons ----------
            // Ce que la saison donne à un dessin, en lavis : ce que son papier retient partout, et ce que le jour y en laisse ; ce que l'ombre retient de plus, et la neige.
            static const float3 LABOURE = float3(0.70, 0.56, 0.42), EN_HERBE = float3(0.70, 0.78, 0.42), EN_EPI = float3(0.60, 0.73, 0.36), MUR = float3(0.99, 0.80, 0.40), CHAUME = float3(0.95, 0.86, 0.62);
            float3 Ble(float jour) { float3 c = lerp(EN_HERBE, EN_EPI, smoothstep(80.0, 120.0, jour)); c = lerp(c, MUR, smoothstep(152.0, 190.0, jour)); c = lerp(c, CHAUME, smoothstep(212.0, 234.0, jour)); c = lerp(c, LABOURE, smoothstep(256.0, 278.0, jour)); return lerp(c, EN_HERBE, smoothstep(304.0, 344.0, jour)); }
            float3 BleDeMars(float jour) { float3 c = lerp(LABOURE, EN_HERBE, smoothstep(92.0, 124.0, jour)); c = lerp(c, EN_EPI, smoothstep(126.0, 152.0, jour)); c = lerp(c, 0.92 * MUR, smoothstep(172.0, 210.0, jour)); c = lerp(c, CHAUME, smoothstep(226.0, 248.0, jour)); return lerp(c, LABOURE, smoothstep(290.0, 330.0, jour)); }
            // Les toits, par façon de bâtir : tuile brune, tuile canal, bardeau, terre, cuivre et tuile.
            static const float3 TOITS[5] = { float3(0.66, 0.34, 0.26), float3(0.86, 0.47, 0.28), float3(0.44, 0.40, 0.38), float3(0.88, 0.76, 0.56), float3(0.72, 0.40, 0.28) };
            // Le jour de l'année d'un arbre : elle avance au chaud et retarde au froid ; tous ne changent pas le même jour. Et s'il a perdu ses feuilles ; les oliviers les gardent.
            float SonJour(float3 temps, float hasard, out float jour) { jour = fmod(_TerreDate.w + clamp((temps.y - 10.8) * 6.0, -40.0, 60.0) + 365.0, 365.0); return jour + 24.0 * (hasard - 0.5); }
            bool EstNu(int sorte, float3 temps, float hasard) { float jour, sien = SonJour(temps, hasard, jour); return (sien < 102.0 || sien > 322.0) && temps.z > 0.3 && !(sorte == VERGER && temps.y > 12.2); }
            // `nu` : le dessin est celui d'un bois en hiver, où l'ombre garde le vert des sapins.
            void Teindre(int sorte, int facon, bool nu, float3 temps, float3 h, out float4 fond, out float4 ombre, out float papier)
            {
                float jour, sien = SonJour(temps, h.x, jour), automne = smoothstep(258.0, 288.0, sien);
                float3 feuille = lerp(lerp(float3(0.74, 0.77, 0.40), float3(0.56, 0.70, 0.42), h.z), lerp(float3(0.92, 0.70, 0.32), float3(0.82, 0.48, 0.25), h.z), automne); if (nu) feuille = lerp(float3(0.84, 0.76, 0.66), float3(0.76, 0.68, 0.60), h.z);
                float neige = NeigeDeLaFeuille(temps); fond = float4(1, 1, 1, 0.62); ombre = float4(0.50, 0.41, 0.35, 0.55 * neige); papier = 0.0;
                if (sorte <= COLLINE) return; papier = 0.45; ombre.a = 0.8 * neige;
                if (nu && _Sortes[sorte].z > 0.0) { fond = float4(lerp(float3(0.82, 0.73, 0.62), float3(0.75, 0.67, 0.60), h.z), 0.30); ombre.rgb = lerp(float3(0.52, 0.63, 0.44), float3(0.44, 0.58, 0.46), h.z) / fond.rgb; return; }
                if (sorte == FUTAIE || sorte == BOSQUET || sorte == MELES || sorte == VERGER || sorte == VIGNES)
                {
                    if (sorte == VERGER && temps.y > 12.2) feuille = float3(0.72, 0.76, 0.56); if (sorte == VIGNES) { feuille = nu ? float3(0.80, 0.68, 0.54) : lerp(float3(0.62, 0.74, 0.38), float3(0.90, 0.50, 0.24), automne); fond = float4(0.96, 0.92, 0.76, 0.3); ombre.rgb = 0.72 * feuille; return; }
                    fond = float4(lerp(float3(1, 1, 1), feuille, sorte == FUTAIE ? 0.92 : 0.80), 0.34); ombre.rgb = lerp(float3(1, 1, 1), feuille * float3(0.72, 0.72, 0.66), 0.92);
                }
                else if (sorte == SAPINS) { fond = float4(lerp(float3(0.62, 0.72, 0.48), float3(0.50, 0.66, 0.50), h.z), 0.26); ombre.rgb = float3(0.44, 0.56, 0.44); }
                else if (sorte == MIDI || sorte == PALMES || sorte == MARAIS) { fond = float4(sorte == MARAIS ? float3(0.74, 0.84, 0.62) : lerp(float3(0.74, 0.76, 0.46), float3(0.62, 0.72, 0.46), h.z), 0.32); ombre.rgb = float3(0.50, 0.56, 0.36); }
                else if (sorte == DUNES) { fond = float4(1.0, 0.92, 0.72, 0.7); ombre.rgb = float3(0.82, 0.62, 0.40); }
                else if (sorte == CHAMPS)
                {
                    // Trois soles : le blé d'hiver, le blé de mars à l'ombre, la jachère au clair.
                    fond = float4(Ble(jour), 0.72); ombre.rgb = BleDeMars(jour) / fond.rgb; papier = 0.62;
                }
                else if (sorte == TROUPEAU) { fond = float4(0.86, 0.92, 0.66, 1.0); ombre.rgb = float3(0.78, 0.72, 0.62); }
                else if (sorte == LANDE) { fond = float4(0.94, 0.90, 0.74, 0.3); ombre.rgb = nu ? float3(0.72, 0.60, 0.46) : lerp(float3(0.92, 0.74, 0.28), float3(0.70, 0.46, 0.56), smoothstep(150.0, 205.0, sien)); }
                else { fond.rgb = 0.92 * feuille; ombre.rgb = TOITS[clamp(facon, 0, 4)] * lerp(0.86, 1.12, h.x); papier = 1.0; }
            }

            // ---------- La grille ----------
            // Ce que porte une place de rase campagne, d'après les parts du couvert autour d'elle ; -1, rien.
            int Campagne(float champs, float pres, float bois, float landes, float3 temps, float3 h, float tirage)
            {
                float a = 0.74 * saturate(champs / 0.42), b = a + 0.18 * saturate(pres / 0.45), c = b + 0.55 * saturate(bois / 0.30), d = c + 0.50 * saturate(landes / 0.45);
                if (tirage < a)
                {
                    float vignes = 0.30 * saturate((temps.y - 9.8) / 3.0) * saturate((temps.z - 0.28) / 0.14), fruits = vignes + lerp(0.06, 0.22, saturate((temps.y - 12.0) / 1.5)); return h.x < vignes ? VIGNES : h.x < fruits ? VERGER : h.x > 0.955 && temps.y < 12.5 ? MOULIN : CHAMPS;
                }
                return tirage < b ? TROUPEAU : tirage < c ? (temps.y < 4.6 ? SAPINS : temps.y < 13.4 ? BOSQUET : MIDI) : tirage < d ? LANDE : -1;
            }
            // Ce que porte la place de ce rang ; -1, rien.
            int Porter(uint rang, out float2 km, out float reste, out float3 hasards)
            {
                km = 0; reste = 0; hasards = 0; uint colonnes = (uint)_DessinsCadre.z; int niveau = (int)_Dessins.y; int2 ij = int2(_DessinsCadre.xy) + int2(rang % colonnes, -(int)(rang / colonnes)), place = ij * (1 << niveau);
                // Chaque place s'efface à sa hauteur à elle, en peu de temps : à toute hauteur, presque tous les dessins sont pleins, et leur écart à l'écran ne change pas.
                int ou = ij.x | ij.y, persiste = ou == 0 ? 8 : firstbitlow((uint)ou), tient = min(niveau + persiste, 4); float monteeIci = _Dessins.y + _Dessins.z, seuil = niveau + persiste + lerp(0.05, 0.92, Hasard(float2(place) + 71.5)); reste = 1.0 - smoothstep(seuil, seuil + 0.06, monteeIci); if (reste <= 0.0) return -1;
                // `portee` : l'écart des places qui durent autant que celle-ci. Tout ce qu'elle lit se lit à cette taille, jamais à celle de la vue : un dessin ne change pas quand on zoome.
                float portee = _Dessins.x * (float)(1 << tient); float2 sens = float2(1.0, _DessinsTaille.y), h2 = Hasard2(float2(place) + 0.5); hasards = float3(Hasard(float2(place) + 97.5), Hasard(float2(place) + 31.5), Hasard(float2(place) + 53.5));
                km = (float2(place) * _Dessins.x + (h2 - 0.5) * 0.72 * _Dessins.x * (float)(1 << min(tient, 2))) * sens; float2 uv = VersLeCadre(km); if (any(uv < 0.0) || any(uv > 1.0)) return -1;
                // Le plus haut et le plus bas autour d'elle.
                float fin = log2(max(0.22 * portee * _TerreRecoin.z, 1.0)), ici = Haut(km, fin), haut = ici, bas = ici; float2 cime = km;
                for (int k = 0; k < 8; k++) { float co, si; sincos(0.7854 * k + 0.4, si, co); float2 q = km + 0.62 * portee * float2(co, si) * sens; float a = Haut(q, fin); if (a > haut) { haut = a; cime = q; } bas = min(bas, a); }
                float leve = haut - bas, monte = saturate((haut - 380.0) / 1500.0) + saturate((leve - 110.0) / 620.0); int sorte = -1;
                if (monte > 0.95 && haut > 480.0 && leve > 260.0) { km = lerp(km, cime, 0.6); uv = VersLeCadre(km); sorte = monte > 1.55 && haut > 1450.0 ? ALPE : MONT; reste = 1.0 - smoothstep(seuil - MONTS_PLUS_RARES, seuil - MONTS_PLUS_RARES + 0.06, monteeIci); if (reste <= 0.0) return -1; }
                uint lieu = LieuDe(uv); if (lieu == 0) return -1; float2 rives = AuxRives(uv); if (rives.x < 1.5) return -1; float h = Haut(km, 1.0); float3 temps = Temps(uv, h);
                if (sorte < 0)
                {
                    // Le couvert autour de la place, à la taille de la portée.
                    float bois = 0, marais = 0, landes = 0, champs = 0, pres = 0;
                    for (int j = 0; j < 5; j++)
                    {
                        float co, si; sincos(1.2566 * j, si, co); float2 q = km + (j == 0 ? 0.0 : 0.36 * portee) * float2(co, si) * sens, uq = VersLeCadre(q); float2 pente; float hq = ReliefDeLoin(q, 1.0, pente), eau = AuxRives(uq).y;
                        Place p = NoterIci(q, uq, hq, length(pente), temps.z, eau, 1.2); Couvert c = Partager(p.notes, LireLesSeuils(uq), float4(0.10, 0.10, 0.10, 0.10)); bois += 0.2 * c.bois; marais += 0.2 * c.marais; landes += 0.2 * (c.landes + c.roche); champs += 0.2 * c.champs; pres += 0.2 * c.pres;
                    }
                    float amas = BruitA(km, 420.0, 2.0).r - 0.5, tirage = hasards.x;
                    if (temps.z < 0.16 && landes > 0.4) sorte = tirage < 0.42 ? DUNES : -1;
                    else if (temps.z < 0.30) sorte = rives.y < 3.0 && tirage < 0.6 ? PALMES : -1;
                    else if (marais > 0.30 && tirage < 0.7) sorte = MARAIS;
                    else if (bois + 0.75 * amas > lerp(0.30, 0.46, tirage)) sorte = temps.y < 4.6 ? SAPINS : temps.y < 8.0 ? MELES : temps.y + 2.2 * (hasards.z - 0.5) < 13.4 ? (bois > lerp(0.34, 0.62, hasards.y) ? FUTAIE : BOSQUET) : MIDI;
                    else if (monte > 0.42 && leve > 110.0 && tirage < 0.7) sorte = COLLINE;
                    else
                    {
                        // Plus la vue monte, plus la campagne se tait : les pays, leurs montagnes et leurs forêts restent.
                        sorte = Campagne(champs, pres, bois, landes, temps, hasards, Hasard(float2(place) + 131.5)); reste *= smoothstep(-0.03, 0.03, lerp(1.0, 0.16, saturate((_TerreVue.y - 200.0) / 420.0)) - Hasard(float2(place) + 177.5));
                    }
                }
                if (sorte < 0) return -1; if (sorte >= COLLINE && (LieuDe(VersLeCadre(km - float2(0.42 * portee, 0))) == 0 || LieuDe(VersLeCadre(km + float2(0.42 * portee, 0))) == 0)) return -1;
                // Rien sous une ville, ni au bord de la carte, où la terre s'efface dans le papier : ni le pied d'un dessin, ni ses côtés, ni son sommet.
                reste *= 1.0 - smoothstep(0.06, 0.40, _TerreEstompe.SampleLevel(sampler_LinearClamp, VersLeCadre(km), 0));
                float coteKm = _DessinsTaille.x * _TerreVue.x, bord = 0.0; float2 demi = coteKm * (sorte <= MONT ? float2(0.56, 1.05) : sorte == COLLINE ? float2(0.40, 0.40) : sorte >= CHAMPS ? float2(0.36, 0.26) : float2(0.33, 0.44));
                for (int m = 0; m < 5; m++) bord = max(bord, _TerreEstompe.SampleLevel(sampler_LinearClamp, VersLeCadre(km + (m < 4 ? float2((m < 2 ? -0.5 : 0.5) * (1 + (m & 1)), 0.25) : float2(0.0, 1.0)) * demi), 0)); reste *= 1.0 - smoothstep(0.45, 0.85, bord);
                reste *= LoinDesVilles(km); if (reste <= 0.01) return -1; float ampleur = sorte <= MONT ? 0.92 : sorte >= CHAMPS ? 0.30 : 0.50, monteKm = 0.5 * ampleur * _DessinsTaille.x * _TerreVue.x;
                uint dessus = LieuDe(VersLeCadre(km + float2(0.0, monteKm))); reste *= LoinDuVillage(km, lieu, ampleur); if (dessus != lieu && dessus != 0) reste *= LoinDuVillage(km, dessus, ampleur);
                if (reste > 0.01) reste *= LoinDesLacs(km, ampleur, sorte <= MONT);
                return reste > 0.01 ? sorte : -1;
            }
            V Poser(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                V o = (V)0; o.clip = float4(2, 2, 2, 1); float2 coin = float2(sommet & 1, sommet >> 1);
                if (_DessinsCadre.w > 0.5 && _DessinsCadre.w < 1.5)
                {
                    float4 q = _OrnementsDeMer[2 * rang]; o.km = q.xy + (2.0 * coin - 1.0) * q.z; o.clip = TransformObjectToHClip(float3(o.km.x, 0.0, o.km.y)); if (_OrnementsDeMer[2 * rang + 1].x < 0.0) coin.x = 1.0 - coin.x;
                    int k = (int)q.w - 1; float2 rangee = float2(k == 1 || k == 3 ? 1.0 : 0.0, k < 2 ? 1.0 : 0.0); coin = lerp(0.003, 0.997, coin); o.uv = k < 0 ? float2(0.5 * coin.x, coin.y) : float2(0.5 + 0.25 * (coin.x + rangee.x), 0.5 * (coin.y + rangee.y)); o.dessin = float4(_Dessins.w, 0, 1, 0); return o;
                }
                float2 km; float reste; float3 h; int sorte, facon = 0; float4 s; float cote = _DessinsTaille.x;
                if (_DessinsCadre.w > 1.5)
                {
                    float4 v; reste = AuVillage(rang + 1, v); if (reste <= 0.0) return o; km = v.xy; reste *= LoinDesVilles(km) * (1.0 - smoothstep(0.06, 0.40, _TerreEstompe.SampleLevel(sampler_LinearClamp, VersLeCadre(km), 0))); if (reste <= 0.01) return o;
                    // Un village a l'une des deux petites images de sa façon, un bourg l'une des deux grandes.
                    facon = (int)floor(v.w); float taille = frac(v.w), grand = taille > 0.5 ? 1.0 : 0.0; h = float3(Hasard(float2(rang, 3.5)), Hasard(float2(rang, 5.5)), Hasard(float2(rang, 9.5))); sorte = VILLAGE; s = float4(_Sortes[VILLAGE].x + facon + 5.0 * (2.0 * grand + step(0.5, h.y)), 1, 0, 0); cote *= grand > 0.5 ? lerp(0.70, 1.0, 2.0 * taille - 1.0) : lerp(0.80, 1.0, 2.0 * taille);
                }
                else { sorte = Porter(rang, km, reste, h); if (sorte < 0) return o; s = _Sortes[sorte]; cote *= sorte <= MONT ? MONTS_PLUS_GRANDS * lerp(0.86, 1.12, h.z) : sorte == COLLINE ? lerp(0.88, 1.10, h.z) : sorte == CHAMPS ? lerp(1.0, 1.24, h.z) : sorte == TROUPEAU ? lerp(0.86, 1.0, h.z) : sorte >= LANDE ? lerp(0.74, 0.90, h.z) : lerp(0.80, 1.14, h.z); }
                float2 px = float2(coin.x - 0.5, coin.y - _DessinsCases.z) * cote; o.km = km + px * _TerreVue.x;
                o.clip = TransformObjectToHClip(float3(km.x, Haut(km, 2.0) * _TerreVue.z, km.y)); o.clip.xy += px * 2.0 / _ScreenParams.xy * float2(1.0, _ProjectionParams.x) * o.clip.w;
                float2 uv = VersLeCadre(km); float3 temps = Temps(uv, Haut(km, 1.0)); bool nu = EstNu(sorte, temps, h.x); if (nu && s.z > 0.0) s.x = s.z;
                float dessin = s.x + floor(h.y * 0.999 * s.y); o.uv = (float2(fmod(dessin, _DessinsCases.x), _DessinsCases.y - 1.0 - floor(dessin / _DessinsCases.x)) + lerp(0.004, 0.996, coin)) / _DessinsCases.xy;
                float papier; Teindre(sorte, facon, nu, temps, h, o.fond, o.ombre, papier); o.teinte = TeinteDuLieu(LieuDe(uv)); o.dessin = float4(reste * _Dessins.w, sorte >= MOULIN ? 1.0 : 0.0, 0, papier); return o;
            }
            half4 Encrer(V i) : SV_Target
            {
                float grain; float3 papier = Papier(i.km, _TerreVue.x, grain);
                if (i.dessin.z > 0.5) { float4 c = SAMPLE_TEXTURE2D_BIAS(_Ornements, sampler_Ornements, i.uv, -0.5); float part = 0.92 * c.a * i.dessin.x; return half4(lerp(c.rgb, c.rgb * papier / max(_TerrePapier.rgb, 0.02), 0.8) * (1.0 + 0.25 * grain) * part, part); }
                float4 d = SAMPLE_TEXTURE2D_BIAS(_Encres, sampler_Encres, i.uv, -0.6); float3 fond = lerp(Lavis(papier, i.teinte.rgb, LAVIS_D_UN_PAYS * (1.0 + 0.5 * grain)), papier, i.dessin.w), clair = papier * 1.05;
                // Un village a ses toits à l'ombre, ses murs au jour, et ses arbres dans les deux à la fois ; tout autre dessin, son lavis, son ombre par-dessus, et le papier que le jour y laisse.
                if (i.dessin.y > 0.5) { fond = lerp(fond, papier * i.ombre.rgb, d.g); fond = lerp(fond, lerp(clair, papier * i.fond.rgb, d.g), d.b); }
                else { fond *= i.fond.rgb * lerp(float3(1, 1, 1), i.ombre.rgb, d.g); fond = lerp(fond, clair, i.fond.a * d.b); }
                fond = lerp(fond, NEIGE_DE_LA_FEUILLE, i.ombre.a * (i.dessin.y > 0.5 ? 0.9 * d.g : 0.35 + 0.65 * d.b) * (1.0 - 0.55 * d.g * (1.0 - i.dessin.y)));
                // Un trait de plume déborde de ce que le dessin cache : il se pose aussi sur ce qui est derrière lui.
                float trait = saturate(1.12 * d.r), part = 1.0 - (1.0 - d.a) * (1.0 - trait); return half4((fond * d.a * (1.0 - trait) + _TerreEncre.rgb * 1.15 * trait) * i.dessin.x, part * i.dessin.x);
            }
            ENDHLSL
        }
    }
}
