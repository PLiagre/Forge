// Ce que l'écran trace sur la feuille de papier (`Shaders/Traits.hlsl`), posé par-dessus ses dessins (`DessinDeCarte.shader`) et sous les noms : le
// maillage du sol, dessiné une fois de plus, ne porte que ces traits et les frontières. Sa matière suit les réglages de celle du sol (`SolDeCarte`).
Shader "Forge/TraitDeCarte"
{
    Properties
    {
        [NoScaleOffset] _Lieux("Lieux", 2D) = "black" {}
        [NoScaleOffset] _Palette("Palette", 2D) = "black" {}
        [NoScaleOffset] _Bords("Distances au bord du lieu et à la côte", 2D) = "white" {}
        [NoScaleOffset] _Frontieres("Distances à la frontière", 2D) = "white" {}
        [NoScaleOffset] _Pays("Pays de chaque lieu", 2D) = "black" {}
        [NoScaleOffset] _Marque("Distances au bord de la cellule marquée", 2D) = "white" {}
        _EncreDesCotes("Encre des côtes", Color) = (0.1, 0.08, 0.06, 1)
        _EncreDesFrontieres("Encre des frontières", Color) = (0.1, 0.08, 0.06, 1)
        _Pas("Pas des lieux, en km", Float) = 1
        _PorteeDesBords("Portée des distances aux bords, en km", Float) = 12
        _PorteeDesFrontieres("Portée des distances aux frontières, en km", Float) = 16
        _PorteeDeLaMarque("Portée des distances à la marque, en km", Float) = 16
        _ForceDesPays("Force du liseré et des frontières des pays : 0 les efface", Float) = 1
        _LieuxMarques("Premier et dernier numéros de texel de la cellule marquée ; -1 sans marque", Vector) = (-1, -1, 0, 0)
        _CouleurDeLaMarque("Couleur du trait de la marque", Color) = (0.1, 0.08, 0.06, 1)
        _LieuxSurvoles("Premier et dernier numéros de texel de la cellule sous la souris ; -1 sans survol", Vector) = (-1, -1, 0, 0)
        _PaysDesigne("Numéro du pays désigné ; 0 sans lui", Float) = 0
        _CouleurDuPaysDesigne("Couleur de la bande du pays désigné", Color) = (0.82, 0.69, 0.38, 1)
        _CouleurDesCercles("Couleur du cercle d'un lieu", Color) = (0.95, 0.9, 0.81, 1)
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry-7" }
        Cull Off ZWrite Off ZTest LEqual Offset -1, -1 Blend One OneMinusSrcAlpha
        Pass
        {
            Name "Traits" Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Vert
            #pragma fragment Tracer
            #include "../../Shaders/Terre.hlsl"
            CBUFFER_START(UnityPerMaterial)
                float4 _Lieux_TexelSize, _Palette_TexelSize;
                float4 _EncreDesCotes, _EncreDesFrontieres, _LieuxMarques, _CouleurDeLaMarque, _LieuxSurvoles, _CouleurDuPaysDesigne, _CouleurDesCercles;
                float _Pas, _PorteeDesBords, _PorteeDesFrontieres, _PorteeDeLaMarque, _ForceDesPays, _PaysDesigne;
            CBUFFER_END
            #include "../../Shaders/Traits.hlsl"
            // Ce qu'une frontière garde de son encre par-dessus un dessin : elle s'y devine sans le rayer.
            static const float FRONTIERE_SUR_UN_DESSIN = 0.6;

            half4 Tracer(V i) : SV_Target
            {
                float2 km = i.km, uv = VersLeCadre(km), dx = ddx(km), dy = ddy(km); float kmParPixel = max(max(length(dx), length(dy)), 1e-6); float4 peint = 0.0;
                Coins c = LireLesCoins(uv); int enFace, ici = LeLieu(c, enFace);
                // Un voile clair, comme celui d'une terre teinte : le sol en garde la part que la feuille ne couvre pas encore.
                Poser(peint, float3(1.0, 1.0, 1.0), ClarteIci(c, ici, enFace, AuBordDuLieu(c, ici, dx, dy).px) * _TerreFeuille.x);
                // Près d'une coupe de la carte, une frontière s'efface dans le papier.
                float surTerre = c.teinte[ici].a > 0.5 ? 1.0 - smoothstep(0.0, 1.0, _TerreEstompe.SampleLevel(sampler_LinearClamp, uv, 0)) : 0.0, designe = EstDesigne(c, ici) ? surTerre : 0.0;
                if (surTerre > 0.0) TracerLaFrontiere(peint, ALaFrontiereDuPays(c, ici, dx, dy).px, kmParPixel, 0.0, designe, max(designe, FRONTIERE_SUR_UN_DESSIN * _TerreFeuille.x * surTerre));
                TracerLaMarque(peint, c, dx, dy, kmParPixel, 1.0); TracerLesCercles(peint, km, dx, dy, kmParPixel, 1.0); return peint;
            }
            ENDHLSL
        }
    }
}
