// La fumée d'un bourg qui brûle, ou d'un camp : des bouffées face à la caméra, qui montent, s'élargissent et se perdent sous le vent ; au
// pied d'un feu, des flammes.
Shader "Forge/FumeeDeCarte"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent-20" }
        Pass
        {
            Name "Fumee" Tags { "LightMode" = "UniversalForward" }
            Cull Off ZWrite Off Blend One OneMinusSrcAlpha
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Monter
            #pragma fragment Pixel
            #include "../../Shaders/Terre.hlsl"
            StructuredBuffer<float4> _Fumees; // le centre du bourg, la place du feu autour de lui ; son y est au-delà de 500 pour un simple feu de camp
            struct V { float4 clip : SV_POSITION; float2 uv : TEXCOORD0; nointerpolation float4 teinte : TEXCOORD1; nointerpolation float2 graine : TEXCOORD2; };
            static const uint BOUFFEES = 12, FLAMMES = 3;
            V Monter(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                V o = (V)0; float4 f = _Fumees[rang]; bool feu = f.w < 500.0; if (!feu) f.w -= 1000.0; float s = _TerreBourg.x * _TerreBourg.y; uint k = sommet / 6, coin = sommet % 6; float2 c = float2(coin == 1 || coin == 2 || coin == 4, coin == 2 || coin == 4 || coin == 5);
                float2 km = f.xy + _TerreBourg.x * f.zw, h2 = Hasard2(km * 40.0 + k * 3.7); bool flamme = k < FLAMMES; float age = frac(_Time.y * (flamme ? 0.9 : 0.05) + (flamme ? h2.x : (k - FLAMMES) / (float)(BOUFFEES - FLAMMES))), taille, monte, voile;
                if (flamme) { taille = feu ? 0.75 * (1.0 - 0.6 * age) : 0.0; monte = 0.2 + 0.7 * age; voile = (1.0 - age) * 0.9; km += s * 0.5 * (h2 - 0.5); }
                else { taille = (feu ? 0.7 : 0.09) + (feu ? 2.3 : 0.34) * age; monte = (feu ? 5.2 : 1.5) * age + (feu ? 0.4 : 0.55); voile = smoothstep(0.0, 0.12, age) * pow(1.0 - age, 1.4) * (feu ? 0.72 : 0.34); km += s * age * float2(feu ? 2.6 : 0.8, feu ? 0.7 : 0.3) + s * (feu ? 0.4 : 0.05) * (h2 - 0.5); }
                float3 monde = TransformObjectToWorld(float3(km.x, HauteurDuSol(km) + s * monte, km.y)) + ((c.x - 0.5) * UNITY_MATRIX_V[0].xyz + (c.y - 0.5) * UNITY_MATRIX_V[1].xyz) * s * taille * 2.0;
                o.clip = TransformWorldToHClip(monde); o.uv = c * 2.0 - 1.0; o.teinte = flamme ? float4(lerp(TEINTE(255, 196, 92), TEINTE(236, 96, 36), age), voile) : float4(lerp(feu ? TEINTE(66, 60, 58) : TEINTE(168, 164, 160), TEINTE(190, 188, 186), age * 0.7), voile); o.graine = h2 * 5.0 + float2(0, age * 0.6); return o;
            }
            half4 Pixel(V i) : SV_Target
            {
                float bosse = _TerreBruit.SampleLevel(sampler_TrilinearRepeat, i.uv * 0.05 + i.graine, 2.0).r, r = length(i.uv) + 0.9 * (bosse - 0.5); float a = i.teinte.a * smoothstep(1.0, 0.25, r) * step(length(i.uv), 1.0);
                return half4(i.teinte.rgb * a, a);
            }
            ENDHLSL
        }
    }
}
