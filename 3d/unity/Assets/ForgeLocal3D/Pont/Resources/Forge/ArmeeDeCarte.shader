// Les figurines d'une armée (`TroupesDeCarte`) : chaque homme se tient sur le sol dessiné, là où est son pied, et porte la livrée de son pays ; la bannière et les écus montrent
// ses armes. Vues de haut, elles se renversent un peu : on les voit toujours de face. Elles se dessinent après la terre, ses arbres et ses bourgs, et passent devant : elles se
// comptent plus près de la caméra qu'elles ne sont, de `AVANCE_KM`, et gardent leur ordre entre elles.
Shader "Forge/ArmeeDeCarte"
{
    Properties
    {
        _Livree("La livrée", Color) = (0.6, 0.1, 0.08, 1)
        [NoScaleOffset] _Ecu("L'écu", 2D) = "white" {}
        [NoScaleOffset] _Banniere("La bannière", 2D) = "white" {}
        _Penche("De combien elles se renversent, en radians", Float) = 0
        _Reste("Ce qui s'en voit", Range(0, 1)) = 1
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest-48" }
        HLSLINCLUDE
        #pragma target 4.5
        #include "../../Shaders/Terre.hlsl"
        CBUFFER_START(UnityPerMaterial)
            float4 _Livree; float _Penche, _Reste;
        CBUFFER_END
        struct A { float4 place : POSITION; float4 normale : NORMAL; float4 teinte : COLOR; float2 uv : TEXCOORD0; float2 pied : TEXCOORD1; float4 etat : TEXCOORD2; };
        static const float AVANCE_KM = 8.0; static const int MAT = 0, METAL = 1, LIVREE = 2, ECU = 3, BANNIERE = 4, ETOFFE = 5, FLAMME = 6;
        int Genre(A a) { return (int)round(a.etat.x * 255.0); }

        // La place d'un sommet, en km de la carte, et sa normale quand il est debout. `penche` : de combien l'homme se renverse, autour de son pied.
        float3 Placer(A a, float penche, out float3 normale)
        {
            float4x4 m = GetObjectToWorldMatrix(); float k = length(float3(m._m00, m._m10, m._m20)); float2 pied = float2(m._m03, m._m23) + k * a.pied; float3 p = a.place.xyz, n = a.normale.xyz; int genre = Genre(a);
            // Une étoffe ondule, d'autant plus qu'elle est loin de sa hampe, et tombe un peu ; une flamme danse.
            if (a.place.w > 0.0) { float loin = a.place.w, onde = 4.6 * loin - 3.4 * _Time.y - 40.0 * a.etat.y; p.z += 0.17 * loin * sin(onde); p.x -= 0.10 * loin * loin; p.y -= 0.13 * loin * loin * (0.8 + 0.2 * sin(1.3 * _Time.y + 9.0 * a.etat.y)); n = normalize(n + float3(0.95 * loin * cos(onde), 0.12 * loin, 0.0)); }
            if (genre == FLAMME) p.xz += 0.05 * p.y * sin(float2(9.0, 7.3) * _Time.y + 30.0 * a.etat.y + 6.0 * p.y);
            normale = n; float s, c; sincos(penche, s, c); return float3(pied.x + k * p.x, HauteurDuSol(pied) + k * (p.y * c - p.z * s), pied.y + k * (p.y * s + p.z * c));
        }
        float4 Devant(float3 local, float derriere = 0.0)
        {
            float3 vue = TransformWorldToView(local); vue.z -= derriere; float4 clip = TransformWViewToHClip(vue), devant = TransformWViewToHClip(float3(vue.xy, min(vue.z + AVANCE_KM, -1.01 * _ProjectionParams.y))); clip.z = devant.z / devant.w * clip.w; return clip;
        }
        // Elles paraissent et s'effacent par points, quand leurs dessins à la plume prennent leur place.
        void Tamiser(float4 ecran) { if (_Reste < 1.0) clip(_Reste - 0.004 - 0.992 * frac(52.9829189 * frac(dot(floor(ecran.xy), float2(0.06711056, 0.00583715))))); }
        ENDHLSL
        Pass
        {
            // Le trait d'encre qui les détache de la terre : la même forme, un peu plus large, vue de derrière, et un peu en retrait pour ne cerner que le contour.
            Name "Trait" Tags { "LightMode" = "SRPDefaultUnlit" }
            Cull Front
            HLSLPROGRAM
            #pragma vertex Border
            #pragma fragment Encrer
            struct V { float4 clip : SV_POSITION; };
            V Border(A a)
            {
                V o; float3 normale, local = Placer(a, _Penche, normale); float4x4 m = GetObjectToWorldMatrix(); o.clip = Devant(local, 0.09 * length(float3(m._m00, m._m10, m._m20))); int genre = Genre(a); if (genre == BANNIERE || genre == ETOFFE || genre == FLAMME) return o;
                float s, c; sincos(_Penche, s, c); float3 vue = mul((float3x3)UNITY_MATRIX_V, float3(normale.x, normale.y * c - normale.z * s, normale.y * s + normale.z * c)); float2 vers = vue.xy / max(length(vue.xy), 1e-3);
                o.clip.xy += vers * float2(1.0, _ProjectionParams.x) * 2.0 * 0.95 * _ScreenParams.y / 1080.0 / _ScreenParams.xy * o.clip.w; return o;
            }
            half4 Encrer(V i) : SV_Target { Tamiser(i.clip); return half4(TEINTE(38, 29, 24), 1); }
            ENDHLSL
        }
        Pass
        {
            Name "Armee" Tags { "LightMode" = "UniversalForward" }
            Cull Off
            HLSLPROGRAM
            #pragma vertex Dresser
            #pragma fragment Peindre
            TEXTURE2D(_Ecu); SAMPLER(sampler_Ecu); TEXTURE2D(_Banniere); SAMPLER(sampler_Banniere);
            struct V { float4 clip : SV_POSITION; float3 normale : TEXCOORD0; float3 km : TEXCOORD1; float4 teinte : TEXCOORD2; float4 uv : TEXCOORD3; nointerpolation float2 etat : TEXCOORD4; };
            V Dresser(A a)
            {
                V o; o.clip = Devant(Placer(a, _Penche, o.normale)); o.km = Placer(a, 0.0, o.normale); float4x4 m = GetObjectToWorldMatrix(); float k = length(float3(m._m00, m._m10, m._m20));
                o.teinte = float4(pow(max(a.teinte.rgb, 0.0), 2.2), a.teinte.a); o.uv = float4(a.uv, SoleilIci(float2(m._m03, m._m23) + k * a.pied), a.place.w); o.etat = float2(Genre(a), a.etat.y); return o;
            }
            half4 Peindre(V i, bool face : SV_IsFrontFace) : SV_Target
            {
                Tamiser(i.clip); int genre = (int)round(i.etat.x); float3 n = normalize(i.normale), couleur = i.teinte.rgb; if (genre == FLAMME) return half4(couleur * float3(2.4, 1.9, 1.2), 1);
                if (genre == LIVREE || genre == ETOFFE) couleur *= _Livree.rgb;
                else if (genre == ECU) couleur = SAMPLE_TEXTURE2D_BIAS(_Ecu, sampler_Ecu, i.uv.xy, -0.5).rgb;
                else if (genre == BANNIERE) couleur = SAMPLE_TEXTURE2D_BIAS(_Banniere, sampler_Banniere, i.uv.xy, -0.6).rgb;
                float soleil = min(i.uv.z, genre == BANNIERE || genre == ETOFFE ? 1.0 : OmbrePortee(i.km, n)), jour = lerp(0.42, 1.0, i.teinte.a); couleur *= lerp(0.93, 1.07, i.etat.y);
                // Une étoffe tendue au vent : le jour la traverse, et ses plis se creusent.
                if (genre == BANNIERE || genre == ETOFFE) return half4(couleur * (0.80 + 0.34 * soleil * saturate(0.5 + 0.9 * n.x * LUMIERE.x)) * CHAUDE, 1);
                float3 lumiere = LumiereDuBati(n, soleil, jour);
                if (genre == METAL)
                {
                    // Le métal rend le ciel par-dessus, la terre par-dessous, et un éclat vers le soleil.
                    float3 demi = normalize(LUMIERE + normalize(UNITY_MATRIX_V[2].xyz)), ciel = lerp(TEINTE(96, 84, 70), TEINTE(222, 232, 246), smoothstep(-0.35, 0.75, n.y));
                    return half4(couleur * (0.62 * lumiere + 0.75 * ciel * jour) + soleil * jour * 0.85 * pow(saturate(dot(n, demi)), 30.0), 1);
                }
                // Un homme ne se perd jamais dans l'ombre : sa livrée se lit de tous côtés.
                return half4(couleur * lerp(lumiere, float3(0.98, 0.95, 0.90) * jour, 0.38) * 1.16, 1);
            }
            ENDHLSL
        }
        Pass
        {
            // Vu de la lumière, pour son ombre (`OmbresDeCarte`).
            Name "Porter" Tags { "LightMode" = "Porter" }
            Cull Off ZWrite On ZTest LEqual ColorMask 0
            HLSLPROGRAM
            #pragma vertex Porter
            #pragma fragment Rien
            float4 Porter(A a) : SV_POSITION { float3 normale; return VersLOmbre(Placer(a, 0.0, normale)); }
            half4 Rien() : SV_Target { return 0; }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly" Tags { "LightMode" = "DepthOnly" }
            Cull Off ZWrite On ColorMask R
            HLSLPROGRAM
            #pragma vertex Dresser
            #pragma fragment Profondeur
            float4 Dresser(A a) : SV_POSITION { float3 normale; return Devant(Placer(a, _Penche, normale)); }
            half Profondeur(float4 ecran : SV_POSITION) : SV_Target { Tamiser(ecran); return ecran.z; }
            ENDHLSL
        }
    }
}
