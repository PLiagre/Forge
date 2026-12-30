// Ce qu'un bourg de la carte couche sur le sol (`PlanDeBourg`) : ses rues et ses chemins, puis ses jardins, ses vergers, ses vignes, ses cours et
// sa place. Chaque bout suit le relief dessiné et reçoit la même lumière que lui ; ses bords se perdent dans l'herbe. Un chemin est de
// terre, une rue de ville est pavée ; un jardin prend la couleur de sa saison, et la neige couvre tout.
Shader "Forge/AbordDeCarte"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry-5" }
        Pass
        {
            Name "Abord" Tags { "LightMode" = "UniversalForward" }
            Cull Off ZWrite Off Blend SrcAlpha OneMinusSrcAlpha Offset -3, -6
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Coucher
            #pragma fragment Peindre
            #include "../../Shaders/Terre.hlsl"
            struct Troncon { float2 a, b, traversA, traversB; float largeA, largeB, voileA, voileB, numero, sorte, deA, deB; };
            struct Enclos { float2 place; float angle, lng, large, sorte, numero, graine; };
            StructuredBuffer<Troncon> _Chemins; StructuredBuffer<Enclos> _Jardins; float _Suit; // 1 : des jardins, 0 : des chemins
            static const int POTAGER = 0, VERGER = 1, VIGNE = 2, COUR = 3, PLACE = 4; static const uint BOUTS = 4, COTES = 6; static const float LEVE_KM = 0.006, FONDU = 1.55;
            struct V { float4 clip : SV_POSITION; float4 ici : TEXCOORD0; float2 km : TEXCOORD1; nointerpolation float4 quoi : TEXCOORD2; float voile : TEXCOORD3; };
            V Coucher(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                V o = (V)0; o.clip = float4(2, 2, 2, 1); uint coin = sommet % 6, carre = sommet / 6; float2 c = float2(coin == 1 || coin == 2 || coin == 4, coin == 2 || coin == 4 || coin == 5); float s = _TerreBourg.x, reste = _TerreBourg.y; if (reste <= 0.0) return o;
                float2 pres;
                if (_Suit > 0.5)
                {
                    Enclos q = _Jardins[rang]; float marge = q.sorte == PLACE ? 1.0 : 1.12; float2 t = ((float2(carre % COTES, carre / COTES) + c) / COTES - 0.5) * marge, m = t * float2(q.lng, q.large); float co, si; sincos(q.angle, si, co);
                    pres = q.place + float2(co * m.x - si * m.y, si * m.x + co * m.y); o.ici = float4(m, q.lng, q.large); o.quoi = float4(q.sorte, q.numero, q.graine, 1); o.voile = 1; o.km = _TerreBourgs[(uint)q.numero].xy;
                }
                else
                {
                    // D'un bout à l'autre, une courbe qui garde le sens de la rue à chacun.
                    Troncon q = _Chemins[rang]; float t = (carre + c.x) / BOUTS, l = length(q.b - q.a), t2 = t * t, t3 = t2 * t; float2 sa = float2(q.traversA.y, -q.traversA.x), sb = float2(q.traversB.y, -q.traversB.x);
                    float2 milieu = (2 * t3 - 3 * t2 + 1) * q.a + (t3 - 2 * t2 + t) * l * sa + (3 * t2 - 2 * t3) * q.b + (t3 - t2) * l * sb, travers = normalize(lerp(q.traversA, q.traversB, t)); float large = lerp(q.largeA, q.largeB, t), cote = (c.y * 2 - 1) * FONDU;
                    pres = milieu + travers * cote * large; o.ici = float4(lerp(q.deA, q.deB, t), cote, large, 0); o.quoi = float4(10.0 + q.sorte, q.numero, 0, 1); o.voile = lerp(q.voileA, q.voileB, t); o.km = _TerreBourgs[(uint)q.numero].xy;
                }
                float2 km = o.km + s * pres, uv = VersLeCadre(km); if (any(uv < 0.0) || any(uv > 1.0)) return o; o.km = km; o.clip = TransformObjectToHClip(float3(km.x, HauteurDuSol(km) + LEVE_KM * s, km.y)); return o;
            }
            // Ce qu'une rangée couvre du sol qui la porte.
            float Rang(float x, float pas, float plein) { float t = abs(frac(x / pas) - 0.5) * 2.0, f = fwidth(x / pas) * 2.0; return lerp(smoothstep(1.0 - plein - f, 1.0 - plein + f, t), plein, saturate(f * 1.2)); }
            half4 Peindre(V i) : SV_Target
            {
                float s = _TerreBourg.x; float2 km = i.km, dx = ddx(km), dy = ddy(km), uv = VersLeCadre(km); float kmParPixel = max(length(dx), length(dy)); float2 rives = AuxRives(uv); float demi; if (rives.x < 0.0 || rives.y < 1.0 && AuCours(km, 0.0, demi) < 0.0) discard;
                float4 bosses = Bruit(km, 0.9), larges = Bruit(km + 3.1, 4.3); float2 pente; float arete, h = Relief(km, kmParPixel, pente, arete); float3 temps = Temps(uv, h); float jour = _TerreDate.w, ete = smoothstep(100.0, 140.0, jour) * (1.0 - smoothstep(280.0, 318.0, jour)); int sorte = (int)round(i.quoi.x); float3 c; float a = i.voile;
                float3 terre = lerp(TEINTE(150, 124, 92), TEINTE(124, 100, 74), bosses.r), herbe = lerp(TEINTE(128, 122, 78), TEINTE(112, 128, 62), ete) * (0.85 + 0.3 * bosses.g);
                if (sorte >= 10)
                {
                    // Deux ornières et l'herbe entre elles sur un chemin ; des pavés usés en ville.
                    float t = abs(i.ici.y) + 0.5 * (bosses.b - 0.5) + 0.25 * (larges.r - 0.5), bord = max(fwidth(i.ici.y), 0.25);
                    if (sorte == 11) { c = lerp(TEINTE(158, 148, 132), TEINTE(130, 121, 108), 0.6 * bosses.a + 0.4 * larges.g) * lerp(0.9, 1.05, smoothstep(1.0, 0.2, abs(i.ici.y))); a *= 1.0 - smoothstep(1.05, 1.05 + bord, abs(i.ici.y) + 0.12 * (bosses.b - 0.5)); }
                    else { float orniere = smoothstep(0.32, 0.10, abs(abs(i.ici.y) - 0.42)); c = lerp(lerp(terre * 1.18, herbe, 0.35 * smoothstep(0.24, 0.05, abs(i.ici.y))), terre * 0.92, 0.45 * orniere); a *= (1.0 - smoothstep(0.92 - 0.5 * bord, 0.92 + bord, t)) * lerp(0.95, 0.8, larges.b); }
                }
                else
                {
                    float2 m = i.ici.xy, d = i.ici.zw * 0.5 - abs(m); float dedans = min(d.x, d.y), net = max(fwidth(m.x) + fwidth(m.y), 0.004);
                    if (sorte == PLACE) { float r = length(m) / (0.5 * i.ici.z); c = i.quoi.z > 0.5 ? lerp(TEINTE(164, 154, 138), TEINTE(140, 131, 116), 0.5 * bosses.a + 0.5 * larges.g) : lerp(terre * 1.15, herbe, 0.30 * smoothstep(0.45, 0.65, larges.r)); a *= 1.0 - smoothstep(0.72, 1.0, r + 0.35 * (larges.b - 0.5) + 0.2 * (bosses.b - 0.5)); }
                    else
                    {
                        if (sorte == POTAGER)
                        {
                            // Des planches de légumes, chacune sa verdure.
                            float pas = 0.075, rang = floor((m.x + 9.0) / pas); float3 vert = lerp(TEINTE(92, 118, 52), TEINTE(138, 142, 74), Hasard(float2(rang, 7.0 + 31.0 * i.quoi.z))); vert = Hasard(float2(rang, 3.0 + 17.0 * i.quoi.z)) > 0.8 ? TEINTE(150, 120, 84) : vert; c = lerp(terre * 0.86, vert * (0.8 + 0.4 * bosses.g), Rang(m.x + 9.0, pas, 0.62) * lerp(0.25, 1.0, ete));
                        }
                        else if (sorte == VIGNE) { float3 cep = lerp(TEINTE(110, 86, 62), lerp(TEINTE(104, 124, 54), TEINTE(168, 112, 50), smoothstep(262.0, 290.0, jour)), smoothstep(110.0, 145.0, jour) * (1.0 - smoothstep(305.0, 322.0, jour))); c = lerp(lerp(terre, TEINTE(178, 152, 110), 0.4), cep * (0.75 + 0.5 * bosses.g), Rang(m.y + 9.0, 0.10, 0.5)); }
                        else if (sorte == VERGER) c = herbe * lerp(1.08, 0.9, smoothstep(0.35, 0.65, larges.g)); else c = lerp(terre * 1.1, TEINTE(190, 164, 108), 0.5 * smoothstep(0.45, 0.65, larges.r));
                        // La haie ou la palissade qui le ferme.
                        float haie = 1.0 - smoothstep(0.018, 0.018 + net, abs(dedans - 0.02)); c = lerp(c, sorte == POTAGER || sorte == COUR ? TEINTE(112, 92, 68) : lerp(TEINTE(96, 84, 58), TEINTE(66, 82, 42), ete) * (0.7 + 0.6 * bosses.r), 0.8 * haie); a *= smoothstep(-0.02 - net, -0.02 + net, dedans + 0.02 * (bosses.b - 0.5));
                    }
                }
                float neige = smoothstep(1.2, -1.8, temps.x + 1.8 * (bosses.a - 0.5)) * saturate(temps.z / 0.25); c = lerp(c, TEINTE(232, 236, 243), neige * (sorte >= 10 ? 0.62 : 0.9));
                return half4(c * LumiereDuSol(km, h, pente, arete, kmParPixel), a * _TerreBourg.y);
            }
            ENDHLSL
        }
    }
}
