// Une pièce d'un bourg de la carte (`BourgsDeCarte`) : une maison, une église, un pan de mur, un château. Sa place se compte autour du centre de
// son bourg, à l'échelle de la vue ; elle se pose sur le sol dessiné. Sa matière prend la couleur du pays où elle est bâtie. Son
// ombre se couche sur le sol, du côté que la lumière de la carte ne voit pas. Une pièce dont le pied serait dans l'eau ne se dessine pas.
Shader "Forge/BourgDeCarte"
{
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }
        HLSLINCLUDE
        #pragma target 4.5
        #include "../../Shaders/Terre.hlsl"
        struct Piece { float2 place; float angle, lng, large, haut, numero, graine; };
        StructuredBuffer<Piece> _Pieces; float _PremierePiece;
        struct A { float3 place : POSITION; float3 normale : NORMAL; float2 matiere : TEXCOORD0; };
        static const int MUR = 0, TOIT = 1, PIERRE = 2, BOIS = 3, ETOFFE = 4, OUVERTURE = 5, DORURE = 6, CHAUX = 7, ARDOISE = 8;

        // La place d'un sommet, en km de la carte, sa normale, et le pied de sa pièce. Faux si la pièce ne se dessine pas.
        bool Placer(A a, Piece q, out float3 local, out float3 normale, out float2 pied, out float sol)
        {
            float4 b = _TerreBourgs[(uint)q.numero]; float s = _TerreBourg.x, reste = _TerreBourg.y, co, si; sincos(q.angle, si, co); local = 0; normale = float3(0, 1, 0); sol = 0;
            float2 ici = float2(a.place.x * q.lng, a.place.z * q.large), centre = b.xy + s * q.place; pied = centre; float2 uv = VersLeCadre(centre);
            if (reste <= 0.0 || any(uv < 0.0) || any(uv > 1.0) || _TerreLieux.Load(int3(uv * _TerreGrilles.xy, 0)) <= 0.0) return false;
            float2 rives = AuxRives(uv); float demi; if (rives.x < 0.05 || (rives.y < 1.0 && AuCours(centre, 0.0, demi) < 0.02)) return false;
            float2 km = centre + s * reste * float2(co * ici.x - si * ici.y, si * ici.x + co * ici.y); sol = HauteurDuSol(a.matiere.y > 0.5 ? km : centre);
            local = float3(km.x, sol + s * reste * a.place.y * q.haut, km.y); float3 n = normalize(float3(a.normale.x / q.lng, a.normale.y / q.haut, a.normale.z / q.large)); normale = float3(co * n.x - si * n.z, n.y, si * n.x + co * n.z); return true;
        }
        ENDHLSL
        Pass
        {
            // Couchée sur le sol le long de la lumière, une seule fois là où deux ombres se croisent.
            Name "Ombre" Tags { "LightMode" = "SRPDefaultUnlit" }
            Cull Off ZWrite Off Blend DstColor Zero Offset -2, -8
            Stencil { Ref 64 ReadMask 64 WriteMask 64 Comp NotEqual Pass Replace }
            HLSLPROGRAM
            #pragma vertex Coucher
            #pragma fragment Assombrir
            float4 Coucher(A a, uint rang : SV_InstanceID) : SV_POSITION
            {
                float3 local, normale; float2 pied; float sol; if (!Placer(a, _Pieces[rang + (uint)_PremierePiece], local, normale, pied, sol)) return float4(2, 2, 2, 1);
                float2 km = local.xz - LUMIERE.xz * (max(local.y - sol, 0.0) / LUMIERE.y); return TransformObjectToHClip(float3(km.x, HauteurDuSol(km) + 0.004, km.y));
            }
            half4 Assombrir() : SV_Target { return half4(0.46, 0.50, 0.62, 1); }
            ENDHLSL
        }
        Pass
        {
            Name "Bourg" Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Batir
            #pragma fragment Peindre
            struct V { float4 clip : SV_POSITION; float3 normale : TEXCOORD0; float2 pied : TEXCOORD1; nointerpolation float4 sorte : TEXCOORD2; nointerpolation float2 temps : TEXCOORD3; };
            V Batir(A a, uint rang : SV_InstanceID)
            {
                V o = (V)0; o.clip = float4(2, 2, 2, 1); Piece q = _Pieces[rang + (uint)_PremierePiece]; float3 local; float2 pied; float sol; if (!Placer(a, q, local, o.normale, pied, sol)) return o;
                o.clip = TransformObjectToHClip(local); o.pied = float2(a.place.y, 0); o.sorte = float4(a.matiere.x, _TerreBourgs[(uint)q.numero].w, abs(q.graine), q.graine < 0.0 ? 1.0 : 0.0);
                float2 pente; float3 temps = Temps(VersLeCadre(pied), ReliefDePres(pied, pente)); o.temps = float2(lerp(0.5, 1.0, _TerreOmbres.SampleLevel(sampler_LinearClamp, VersLeRelief(pied), 0)), smoothstep(1.2, -1.8, temps.x) * saturate(temps.z / 0.25)); return o;
            }
            static const int TEMPERE = 0, MIDI = 1, NORD = 2, ARIDE = 3;
            float3 Couleur(int matiere, int facon, float graine)
            {
                float a = frac(graine * 7.13), clarte = lerp(0.88, 1.12, frac(graine * 31.7));
                if (matiere == MUR) return clarte * (facon == MIDI ? lerp(TEINTE(226, 204, 164), TEINTE(212, 180, 134), a) : facon == NORD ? lerp(TEINTE(132, 100, 72), TEINTE(112, 86, 64), a) : facon == ARIDE ? lerp(TEINTE(232, 212, 172), TEINTE(212, 184, 140), a) : lerp(TEINTE(220, 206, 178), TEINTE(198, 180, 148), a));
                if (matiere == TOIT) return clarte * (facon == MIDI ? lerp(TEINTE(206, 122, 78), TEINTE(178, 94, 60), a) : facon == NORD ? lerp(TEINTE(116, 98, 74), TEINTE(92, 82, 70), a) : facon == ARIDE ? TEINTE(196, 168, 124) : a < 0.55 ? TEINTE(166, 82, 56) : a < 0.82 ? TEINTE(146, 112, 78) : TEINTE(104, 104, 110));
                if (matiere == PIERRE) return facon == MIDI ? TEINTE(214, 194, 158) : facon == ARIDE ? TEINTE(216, 186, 140) : facon == NORD ? TEINTE(166, 162, 156) : TEINTE(190, 182, 166);
                if (matiere == BOIS) return TEINTE(116, 86, 60);
                if (matiere == ETOFFE) return a < 0.62 ? TEINTE(232, 220, 194) : TEINTE(168, 56, 44);
                if (matiere == OUVERTURE) return TEINTE(74, 62, 52);
                if (matiere == DORURE) return TEINTE(226, 184, 92);
                if (matiere == CHAUX) return TEINTE(238, 230, 214);
                return facon == NORD ? TEINTE(110, 92, 72) : facon == MIDI ? TEINTE(184, 100, 66) : TEINTE(92, 106, 124);
            }
            half4 Peindre(V i) : SV_Target
            {
                float3 n = normalize(i.normale); int matiere = (int)round(i.sorte.x); float3 couleur = Couleur(matiere, (int)round(i.sorte.y), i.sorte.z);
                couleur = lerp(couleur, TEINTE(58, 50, 46) * (0.8 + 0.4 * i.sorte.z), i.sorte.w * 0.86); couleur = lerp(couleur, TEINTE(236, 240, 247), i.temps.y * smoothstep(0.3, 0.75, n.y) * (matiere == OUVERTURE ? 0.3 : 0.88));
                // Un mur au nord-ouest renvoie de sa lumière à ceux d'en face : une façade à l'ombre garde sa couleur.
                float direct = saturate(dot(n, LUMIERE)) / LUMIERE.y * i.temps.x, renvoi = 0.5 - 0.5 * dot(n, LUMIERE); float3 lumiere = 0.70 * direct * CHAUDE + (0.34 + 0.16 * n.y + 0.14 * renvoi) * FROIDE * float3(1.1, 1.0, 0.9);
                return half4(couleur * lumiere * lerp(0.70, 1.06, saturate(i.pied.x / 0.45)), 1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly" Tags { "LightMode" = "DepthOnly" }
            ColorMask R
            HLSLPROGRAM
            #pragma vertex Batir
            #pragma fragment Profondeur
            float4 Batir(A a, uint rang : SV_InstanceID) : SV_POSITION { float3 local, normale; float2 pied; float sol; return Placer(a, _Pieces[rang + (uint)_PremierePiece], local, normale, pied, sol) ? TransformObjectToHClip(local) : float4(2, 2, 2, 1); }
            half Profondeur(float4 clip : SV_POSITION) : SV_Target { return clip.z; }
            ENDHLSL
        }
    }
}
