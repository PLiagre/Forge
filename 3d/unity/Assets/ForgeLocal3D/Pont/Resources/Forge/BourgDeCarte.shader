// Un bâtiment d'un bourg de la carte (`BourgsDeCarte`), fait des matières de Chambéry (`BatisDeCarte`). Sa place se compte autour du centre de
// son bourg, à l'échelle de la vue ; il se pose sur le sol dessiné, et ses fondations le suivent. Une bannière ondule, les ailes d'un
// moulin tournent, la neige tient sur les toits. Un bâtiment dont le pied serait dans l'eau ne se dessine pas, sauf un pont.
Shader "Forge/BourgDeCarte"
{
    Properties { [NoScaleOffset] _Bati("Matières du bâti", 2DArray) = "white" {} }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }
        HLSLINCLUDE
        #pragma target 4.5
        #include "../../Shaders/Terre.hlsl"
        struct Piece { float2 place; float angle, lng, taille, numero, graine, garde; };
        StructuredBuffer<Piece> _Pieces; float _PremierePiece, _Suit; // _Suit : 1, chaque sommet repose sur le sol qui est sous lui
        struct A { float4 place : POSITION; float3 normale : NORMAL; float4 teinte : COLOR; float2 uv : TEXCOORD0; float4 etat : TEXCOORD1; };
        static const float KM_PAR_METRE = 0.06, SOUS_TERRE = 0.02;

        // La place d'un sommet, en km de la carte, sa normale, et le pied de sa pièce. Faux si la pièce ne se dessine pas.
        bool Placer(A a, Piece q, out float3 local, out float3 normale, out float2 pied)
        {
            float4 b = _TerreBourgs[(uint)q.numero]; float s = _TerreBourg.x, reste = _TerreBourg.y, co, si; sincos(q.angle, si, co); local = 0; normale = float3(0, 1, 0); pied = b.xy + s * q.place; float2 uv = VersLeCadre(pied);
            if (reste <= 0.0 || any(uv < 0.0) || any(uv > 1.0) || _TerreLieux.Load(int3(uv * _TerreGrilles.xy, 0)) <= 0.0) return false;
            float3 p = a.place.xyz, n = a.normale;
            // Les ailes d'un moulin tournent autour de leur axe, chacune à son allure ; une étoffe ondule, d'autant plus qu'elle est loin de sa hampe.
            if (a.place.w > 0.0) { float t = _Time.y * (0.5 + 0.5 * frac(abs(q.graine) * 7.7)) + 40.0 * q.graine, ct, st; sincos(t, st, ct); float2 r = p.xy - float2(0, a.place.w); p.xy = float2(0, a.place.w) + float2(ct * r.x - st * r.y, st * r.x + ct * r.y); n.xy = float2(ct * n.x - st * n.y, st * n.x + ct * n.y); }
            if (a.etat.a > 0.5) { float onde = 3.1 * _Time.y + 60.0 * q.graine - 0.9 * p.x, bat = saturate(0.16 * abs(p.x + 0.2)); p.z += 0.75 * bat * sin(onde); p.y -= 0.5 * bat * (0.5 + 0.5 * sin(0.37 * onde)); n = normalize(n + float3(0.6 * cos(onde), 0, 0)); }
            // De plus loin, une maison grossit sur son pied, et se retire quand elle n'a plus la place ; ce qui fait reconnaître le bourg grossit moins, et un
            // mur ne prend que de la hauteur et de l'épaisseur : il tient toujours à ses voisins.
            float gros = _TerreBourg.z; if (q.garde < 50.0) { float encore = saturate((q.garde - gros) / 0.18 + 1.0); if (encore <= 0.0) return false; gros *= encore; } else gros = 1.0 + 0.5 * (gros - 1.0);
            if (_Suit > 0.5) p.yz *= gros; else p *= gros;
            float k = s * reste * KM_PAR_METRE * q.taille; float2 ici = float2(p.x * q.lng, p.z), km = pied + k * float2(co * ici.x - si * ici.y, si * ici.x + co * ici.y);
            float sol = HauteurDuSol(_Suit > 0.5 ? km : pied), y = sol + k * p.y; if (p.y < 0.0 && _Suit < 0.5) y = min(y, HauteurDuSol(km) - SOUS_TERRE);
            local = float3(km.x, y, km.y); n = normalize(float3(n.x / q.lng, n.y, n.z)); normale = float3(co * n.x - si * n.z, n.y, si * n.x + co * n.z); return true;
        }
        ENDHLSL
        Pass
        {
            Name "Bourg" Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Batir
            #pragma fragment Peindre
            Texture2DArray<float4> _Bati; float4 _CouchesDuBati[32]; // l'inverse du côté d'un carreau, son gain, ce que la neige y tient, de combien elle se brouille
            struct V { float4 clip : SV_POSITION; float3 normale : TEXCOORD0; float3 km : TEXCOORD1; float4 teinte : TEXCOORD2; float3 uv : TEXCOORD3; nointerpolation float4 etat : TEXCOORD4; nointerpolation float4 lieu : TEXCOORD5; };
            V Batir(A a, uint rang : SV_InstanceID)
            {
                V o = (V)0; o.clip = float4(2, 2, 2, 1); Piece q = _Pieces[rang + (uint)_PremierePiece]; float3 local; float2 pied; if (!Placer(a, q, local, o.normale, pied)) return o;
                o.clip = TransformObjectToHClip(local); o.km = local; o.teinte = float4(pow(max(a.teinte.rgb, 0.0), 2.2), a.teinte.a); o.uv = float3(a.uv * float2(abs(a.normale.x) > 0.7 ? 1.0 : q.lng, 1.0), a.place.y); o.etat = a.etat;
                float2 pente; float h = ReliefDePres(pied, pente); float3 temps = Temps(VersLeCadre(pied), h); o.lieu = float4(SoleilIci(pied), smoothstep(1.2, -1.8, temps.x) * saturate(temps.z / 0.25), abs(q.graine), q.graine < 0.0 ? 1.0 : 0.0);
                if (a.etat.r * 255.0 > 253.5 && a.etat.r * 255.0 < 254.5) o.teinte.rgb = TeinteDuLieu((uint)q.numero).rgb; return o;
            }
            // Un carreau couvre deux fois plus de mur qu'à Chambéry : vu de si haut, son dessin se lit encore.
            static const float AGRANDI = 0.5, FLOU = -0.6;
            half4 Peindre(V i) : SV_Target
            {
                float3 n = normalize(i.normale); uint c = (uint)round(i.etat.x * 255.0); float3 couleur = i.teinte.rgb; float neige = 0.9; float2 d = ddx(i.km.xz), e = ddy(i.km.xz); float kmParPixel = max(length(d), length(e));
                if (c < 32) { float4 r = _CouchesDuBati[c]; couleur *= _Bati.SampleBias(sampler_TrilinearRepeat, float3(i.uv.xy * r.x * AGRANDI, c), FLOU).rgb * r.y * lerp(0.8, 1.2, i.etat.y); neige = r.z; }
                couleur = pow(max(couleur, 0.0), 0.86) * 1.06 * lerp(0.86, 1.14, frac(i.lieu.z * 31.7));
                // Aucun toit n'a la tuile ni l'âge de son voisin : l'un tire au brun, l'autre à l'ocre, un troisième a grisé.
                float toit = smoothstep(0.25, 0.5, n.y) * saturate(4.0 * (couleur.r - couleur.b)) * step(2.0, i.uv.z), nuance = frac(i.lieu.z * 57.3), age = frac(i.lieu.z * 83.9);
                couleur *= lerp(1.0, lerp(float3(0.62, 0.52, 0.50), float3(0.98, 0.94, 0.80), nuance), toit); couleur = lerp(couleur, dot(couleur, float3(0.4, 0.4, 0.2)) * float3(1.12, 1.0, 0.86), 0.62 * toit * age * age);
                couleur = lerp(couleur, TEINTE(52, 45, 41) * (0.8 + 0.4 * i.lieu.z), i.lieu.w * 0.86);
                couleur = lerp(couleur, TEINTE(236, 240, 247), i.lieu.y * smoothstep(0.3, 0.75, n.y) * neige);
                // Le jour qui l'atteint, et le pied d'un mur, où le sol le lui dispute.
                float jour = i.teinte.a * lerp(0.62, 1.0, saturate(i.uv.z / 5.0)); return half4(couleur * LumiereDuBati(n, min(i.lieu.x, OmbrePortee(i.km, n)), jour), 1);
            }
            ENDHLSL
        }
        Pass
        {
            // Vu de la lumière, pour son ombre (`OmbresDeCarte`).
            Name "Porter" Tags { "LightMode" = "Porter" }
            Cull Off ZWrite On ZTest LEqual ColorMask 0
            HLSLPROGRAM
            #pragma vertex Batir
            #pragma fragment Rien
            float4 Batir(A a, uint rang : SV_InstanceID) : SV_POSITION { float3 local, normale; float2 pied; return Placer(a, _Pieces[rang + (uint)_PremierePiece], local, normale, pied) ? VersLOmbre(local) : float4(2, 2, 2, 1); }
            half4 Rien() : SV_Target { return 0; }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly" Tags { "LightMode" = "DepthOnly" }
            ColorMask R
            HLSLPROGRAM
            #pragma vertex Batir
            #pragma fragment Profondeur
            float4 Batir(A a, uint rang : SV_InstanceID) : SV_POSITION { float3 local, normale; float2 pied; return Placer(a, _Pieces[rang + (uint)_PremierePiece], local, normale, pied) ? TransformObjectToHClip(local) : float4(2, 2, 2, 1); }
            half Profondeur(float4 clip : SV_POSITION) : SV_Target { return clip.z; }
            ENDHLSL
        }
    }
}
