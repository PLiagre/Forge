// La brume : plus dense au fond de la vallée, plus claire vers le soleil. Une seule passe sur l'image, après le ciel : elle
// lit la profondeur, et se fond par-dessus. Les montagnes s'y perdent, le bas du ciel aussi.
Shader "Forge/Montagne/Brume"
{
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            Name "Brume"
            ZWrite Off ZTest Always Cull Off
            Blend One SrcAlpha, Zero One
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Pixel
            #pragma target 4.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"
            float4 _BrumeCouleur;   // la lumière du ciel dans la brume
            float4 _BrumeSoleil;    // celle du soleil ; l'étroitesse du halo dans l'alpha
            float4 _BrumeForme;     // densité par mètre au sol ; hauteur de chute ; altitude du sol ; densité de fond
            float4 _BrumeDirection; // vers le soleil ; opacité maximale
            half4 Pixel(Varyings i) : SV_Target
            {
                float z = SampleSceneDepth(i.texcoord);
                bool ciel = z == UNITY_RAW_FAR_CLIP_VALUE;
                float3 p = ComputeWorldSpacePosition(i.texcoord, ciel ? 0.00001 : z, UNITY_MATRIX_I_VP), o = _WorldSpaceCameraPos, v = p - o;
                float d = ciel ? 42000 : length(v);
                v = normalize(v);
                // L'intégrale d'une densité qui décroît en exponentielle avec l'altitude.
                float h = _BrumeForme.y, a = exp(-max(-60, o.y - _BrumeForme.z) / h), b = v.y * d / h;
                float epais = _BrumeForme.x * a * (abs(b) > 0.001 ? d * (1 - exp(-max(b, -40))) / b : d) + _BrumeForme.w * d * (ciel ? exp(-saturate(v.y) * 14) : 1);
                float passe = max(exp(-epais), 1 - _BrumeDirection.w);
                half face = saturate(dot(v, _BrumeDirection.xyz) * 0.5 + 0.5);
                half3 c = _BrumeCouleur.rgb + _BrumeSoleil.rgb * pow(face, _BrumeSoleil.a);
                return half4(c * (1 - passe), passe);
            }
            ENDHLSL
        }
    }
}
