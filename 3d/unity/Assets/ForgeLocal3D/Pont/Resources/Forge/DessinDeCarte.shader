// Un dessin à la plume de la carte de papier (`DessinsDeCarte`) : un carré debout face à la caméra, dont le pied tient à une place de la terre. Cette
// place dit elle-même ce qu'elle porte : une alpe, un mont ou une colline d'après le vrai relief, un bois, des dunes ou un marais d'après le couvert
// servi (`Terre.hlsl`). Le dessin cache ce qui est derrière lui sous le lavis de son pays. Les ornements de la mer viennent d'une liste.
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
            float4 _DessinsCadre;   // la première place, la plus au nord ; le nombre de colonnes ; 1 pour les ornements de la mer
            float4 _DessinsTaille;  // le côté d'une case en pixels ; ce que l'écart garde du nord au sud ; le nombre de places réservées
            float4 _DessinsCases;   // les colonnes et les rangées de la planche ; la hauteur du pied dans une case ; le côté d'une case, en texels
            float4 _Sortes[10], _Reserves[128], _OrnementsDeMer[32];
            static const int ALPE = 0, MONT = 1, COLLINE = 2, BOIS = 3, SAPINS = 4, MELES = 5, MIDI = 6, PALMES = 7, DUNES = 8, MARAIS = 9;
            struct V { float4 clip : SV_POSITION; float2 uv : TEXCOORD0; float2 km : TEXCOORD1; nointerpolation float4 teinte : TEXCOORD2; nointerpolation float4 dessin : TEXCOORD3; }; // sa part, ce que le vert y prend, si c'est un ornement

            // De combien une montagne s'efface plus tôt qu'un bois, en octaves de l'écart, et de combien elle est plus grande.
            static const float MONTS_PLUS_RARES = 0.62, MONTS_PLUS_GRANDS = 1.32;
            float Haut(float2 km, float niveau) { return AltitudeDeLoin(VersLeRelief(km), niveau); }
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
                    // Le couvert autour de la place, à la taille de la portée : ses bois, ses landes, ses marais.
                    float bois = 0, marais = 0, landes = 0;
                    for (int j = 0; j < 5; j++)
                    {
                        float co, si; sincos(1.2566 * j, si, co); float2 q = km + (j == 0 ? 0.0 : 0.36 * portee) * float2(co, si) * sens, uq = VersLeCadre(q); float2 pente; float hq = ReliefDeLoin(q, 1.0, pente), eau = AuxRives(uq).y;
                        Place p = NoterIci(q, uq, hq, length(pente), temps.z, eau, 1.2); Couvert c = Partager(p.notes, LireLesSeuils(uq), float4(0.10, 0.10, 0.10, 0.10)); bois += 0.2 * c.bois; marais += 0.2 * c.marais; landes += 0.2 * (c.landes + c.roche);
                    }
                    float amas = BruitA(km, 420.0, 2.0).r - 0.5, tirage = hasards.x;
                    if (temps.z < 0.16 && landes > 0.4) sorte = tirage < 0.42 ? DUNES : -1;
                    else if (temps.z < 0.30) sorte = rives.y < 3.0 && tirage < 0.6 ? PALMES : -1;
                    else if (marais > 0.30 && tirage < 0.7) sorte = MARAIS;
                    else if (bois + 0.75 * amas > lerp(0.30, 0.46, tirage)) sorte = temps.y < 4.6 ? SAPINS : temps.y < 8.0 ? MELES : temps.y + 2.2 * (hasards.z - 0.5) < 13.4 ? BOIS : MIDI;
                    else if (monte > 0.42 && leve > 110.0 && tirage < 0.7) sorte = COLLINE;
                }
                if (sorte < 0) return -1; if (sorte >= COLLINE && (LieuDe(VersLeCadre(km - float2(0.42 * portee, 0))) == 0 || LieuDe(VersLeCadre(km + float2(0.42 * portee, 0))) == 0)) return -1;
                // Rien sous une ville.
                for (int r = 0; r < (int)_DessinsTaille.z; r++) { float4 e = _Reserves[r]; reste *= smoothstep(0.75, 1.25, length((km - e.xy) / _TerreVue.x + float2(0.0, 0.18 * _DessinsTaille.x)) / max(e.z, 1.0)); }
                return reste > 0.01 ? sorte : -1;
            }
            V Poser(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                V o = (V)0; o.clip = float4(2, 2, 2, 1); float2 coin = float2(sommet & 1, sommet >> 1);
                if (_DessinsCadre.w > 0.5)
                {
                    float4 q = _OrnementsDeMer[2 * rang]; o.km = q.xy + (2.0 * coin - 1.0) * q.z; o.clip = TransformObjectToHClip(float3(o.km.x, 0.0, o.km.y)); if (_OrnementsDeMer[2 * rang + 1].x < 0.0) coin.x = 1.0 - coin.x;
                    int k = (int)q.w - 1; float2 rangee = float2(k == 1 || k == 3 ? 1.0 : 0.0, k < 2 ? 1.0 : 0.0); coin = lerp(0.003, 0.997, coin); o.uv = k < 0 ? float2(0.5 * coin.x, coin.y) : float2(0.5 + 0.25 * (coin.x + rangee.x), 0.5 * (coin.y + rangee.y)); o.dessin = float4(_Dessins.w, 0, 1, 0); return o;
                }
                float2 km; float reste; float3 h; int sorte = Porter(rang, km, reste, h); if (sorte < 0) return o;
                float cote = _DessinsTaille.x * lerp(0.88, 1.10, h.z) * (sorte <= MONT ? MONTS_PLUS_GRANDS : 1.0); float2 px = float2(coin.x - 0.5, coin.y - _DessinsCases.z) * cote; o.km = km + px * _TerreVue.x;
                o.clip = TransformObjectToHClip(float3(km.x, Haut(km, 2.0) * _TerreVue.z, km.y)); o.clip.xy += px * 2.0 / _ScreenParams.xy * float2(1.0, _ProjectionParams.x) * o.clip.w;
                float4 s = _Sortes[sorte]; float dessin = s.x + floor(h.y * 0.999 * s.y); o.uv = (float2(fmod(dessin, _DessinsCases.x), _DessinsCases.y - 1.0 - floor(dessin / _DessinsCases.x)) + lerp(0.004, 0.996, coin)) / _DessinsCases.xy;
                o.teinte = TeinteDuLieu(LieuDe(VersLeCadre(km))); o.dessin = float4(reste * _Dessins.w, sorte >= BOIS && sorte <= PALMES || sorte == MARAIS ? 1.0 : 0.0, 0, 0); return o;
            }
            half4 Encrer(V i) : SV_Target
            {
                float grain; float3 papier = Papier(i.km, _TerreVue.x, grain);
                if (i.dessin.z > 0.5) { float4 c = SAMPLE_TEXTURE2D_BIAS(_Ornements, sampler_Ornements, i.uv, -0.5); float part = 0.92 * c.a * i.dessin.x; return half4(lerp(c.rgb, c.rgb * papier / max(_TerrePapier.rgb, 0.02), 0.8) * (1.0 + 0.25 * grain) * part, part); }
                float4 d = SAMPLE_TEXTURE2D_BIAS(_Encres, sampler_Encres, i.uv, -0.6); float3 fond = Lavis(papier, i.teinte.rgb, LAVIS_D_UN_PAYS * (1.0 + 0.5 * grain));
                // Les arbres prennent un lavis de vert olive, les montagnes un lavis de sépia ; le jour y laisse le papier.
                fond *= lerp(float3(1, 1, 1), float3(0.62, 0.72, 0.36), 0.62 * i.dessin.y); fond *= lerp(float3(1, 1, 1), lerp(float3(0.46, 0.36, 0.30), float3(0.42, 0.50, 0.26), i.dessin.y), 0.92 * d.g); fond = lerp(fond, papier * 1.05, (i.dessin.y > 0.5 ? 0.30 : 0.62) * d.b);
                // Un trait de plume déborde de ce que le dessin cache : il se pose aussi sur ce qui est derrière lui.
                float trait = saturate(1.12 * d.r), part = 1.0 - (1.0 - d.a) * (1.0 - trait); return half4((fond * d.a * (1.0 - trait) + _TerreEncre.rgb * 1.15 * trait) * i.dessin.x, part * i.dessin.x);
            }
            ENDHLSL
        }
    }
}
