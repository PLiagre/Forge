// Effets d'explosion, fumée volumétrique, poussière, onde de choc et marques d'impact pour URP HDR.
// Mode `_Mode` : 0 = fumée/poussière molle fondue au décor ; 1 = flamme/explosion HDR additive ;
// 2 = onde de choc radiale ; 3 = cratère / impact de balle persistant.
Shader "Forge/Montagne/EffetDestruction"
{
    Properties
    {
        _Couleur("Couleur HDR", Color) = (1, 0.5, 0.1, 1)
        _Mode("Mode (0 fumee, 1 feu, 2 onde, 3 impact)", Float) = 0
        _Douceur("Profondeur de fondu", Float) = 0.8
        _SrcBlend("SrcBlend", Float) = 5
        _DstBlend("DstBlend", Float) = 10
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent+5" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Blend [_SrcBlend] [_DstBlend]
            ZWrite Off
            Cull Off
            Offset -2, -2

            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Sommet
            #pragma fragment Pixel
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"

            CBUFFER_START(UnityPerMaterial)
            half4 _Couleur;
            float _Mode;
            float _Douceur;
            CBUFFER_END

            struct Entree
            {
                float3 position : POSITION;
                half4 couleur : COLOR;
                float2 uv : TEXCOORD0;
            };

            struct Passage
            {
                float4 clip : SV_POSITION;
                half4 couleur : COLOR;
                float2 uv : TEXCOORD0;
                float3 monde : TEXCOORD1;
            };

            float Hash21(float2 p)
            {
                p = frac(p * float2(123.34, 456.21));
                p += dot(p, p + 45.32);
                return frac(p.x * p.y);
            }

            float BruitDoux(float2 p)
            {
                float2 i = floor(p), f = frac(p);
                f = f * f * (3.0 - 2.0 * f);
                float a = Hash21(i), b = Hash21(i + float2(1, 0));
                float c = Hash21(i + float2(0, 1)), d = Hash21(i + float2(1, 1));
                return lerp(lerp(a, b, f.x), lerp(c, d, f.x), f.y);
            }

            float Fbm(float2 p)
            {
                return BruitDoux(p) * 0.55 + BruitDoux(p * 2.13 + 7.1) * 0.30 + BruitDoux(p * 4.37 + 19.4) * 0.15;
            }

            Passage Sommet(Entree e)
            {
                Passage o;
                o.monde = TransformObjectToWorld(e.position);
                o.clip = TransformWorldToHClip(o.monde);
                o.couleur = e.couleur * _Couleur;
                o.uv = e.uv;
                return o;
            }

            half FonduProfondeur(float4 clip, float epais)
            {
                if (epais <= 0.001) return 1;
                float2 uv = clip.xy / _ScaledScreenParams.xy;
                float fond = LinearEyeDepth(SampleSceneDepth(uv), _ZBufferParams);
                float ici = LinearEyeDepth(clip.z, _ZBufferParams);
                return saturate((fond - ici) / epais);
            }

            half4 Pixel(Passage i) : SV_Target
            {
                float2 p = i.uv * 2.0 - 1.0;
                float r = length(p);
                clip(1.0 - r);

                float n = Fbm(p * 2.6 + float2(_Time.y * 0.45, -_Time.y * 0.65) + i.monde.xz * 0.17);

                if (_Mode > 2.5)
                {
                    // Cratère / impact de balle persistant : cœur noirci + couronne de pierre ébréchée.
                    float bord = r + (Fbm(p * 4.8 + i.monde.xy * 1.9) - 0.5) * 0.34;
                    float trou = 1.0 - smoothstep(0.22, 0.52, bord);
                    float suie = 1.0 - smoothstep(0.32, 0.92, bord);
                    float eclat = smoothstep(0.32, 0.54, bord) * (1.0 - smoothstep(0.56, 0.84, bord));
                    half3 c = lerp(i.couleur.rgb * 0.35, half3(0.02, 0.018, 0.016), saturate(trou * 1.2 + suie * 0.6));
                    c = lerp(c, i.couleur.rgb * 1.15, eclat * 0.45);
                    half a = saturate(suie * 0.92 + eclat * 0.55) * i.couleur.a;
                    clip(a - 0.02);
                    return half4(c, a);
                }

                if (_Mode > 1.5)
                {
                    // Onde de choc radiale expansive.
                    float anneau = exp(-pow((r - 0.78) * 9.0, 2.0));
                    float voile = smoothstep(0.25, 0.82, r) * (1.0 - smoothstep(0.82, 1.0, r));
                    half a = saturate((anneau * 0.85 + voile * 0.35) * (0.7 + 0.5 * n)) * i.couleur.a * FonduProfondeur(i.clip, 0.4);
                    return half4(i.couleur.rgb * (1.0 + anneau * 1.6), a);
                }

                if (_Mode > 0.5)
                {
                    // Explosion / boule de feu / étincelles HDR.
                    float forme = saturate((1.0 - r * r) * 1.35 + (n - 0.45) * 0.85);
                    float coeur = pow(saturate(1.0 - r * 1.25 + (n - 0.5) * 0.4), 2.0);
                    half3 feu = lerp(i.couleur.rgb, i.couleur.rgb * half3(2.8, 2.1, 1.15) + half3(1.5, 0.9, 0.25), coeur);
                    half a = saturate(forme * forme) * i.couleur.a * FonduProfondeur(i.clip, _Douceur);
                    return half4(feu * a, a);
                }

                // Fumée dense ou poussière de maçonnerie volumétrique.
                float nuage = saturate((1.0 - r * r) * 1.3 + (n - 0.46) * 0.95);
                half a = saturate(nuage * nuage * 1.2) * i.couleur.a * FonduProfondeur(i.clip, _Douceur);
                clip(a - 0.004);
                half eclaire = 0.58 + 0.42 * saturate(-p.y * 0.6 + 0.55 + (n - 0.5) * 0.5);
                return half4(i.couleur.rgb * eclaire, a);
            }
            ENDHLSL
        }
    }
}
