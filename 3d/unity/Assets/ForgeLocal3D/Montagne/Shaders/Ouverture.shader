// Mesure, une fois par changement de la ville, ce qu'on voit de ciel depuis chaque point du sol : douze directions, l'horizon
// le plus haut de chacune. Rouge, la part du ciel ; vert, la hauteur moyenne du bâti alentour ; bleu, la hauteur du sol.
Shader "Hidden/Forge/Montagne/Ouverture"
{
    SubShader
    {
        Pass
        {
            ZWrite Off ZTest Always Cull Off
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Pixel
            #pragma target 4.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURE2D(_Hauteurs); TEXTURE2D_FLOAT(_SolHauteur);
            float4 _Cadre, _SolCadre; // coin x, coin z, un sur la largeur, largeur
            struct V { float4 clip : SV_POSITION; float2 uv : TEXCOORD0; };
            V Sommet(uint id : SV_VertexID)
            {
                V o; o.uv = float2((id << 1) & 2, id & 2); o.clip = float4(o.uv * 2 - 1, 0, 1);
                #if UNITY_UV_STARTS_AT_TOP
                o.uv.y = 1 - o.uv.y;
                #endif
                return o;
            }
            float4 Pixel(V i) : SV_Target
            {
                float2 xz = _Cadre.xy + i.uv * _Cadre.w;
                float sol = SAMPLE_TEXTURE2D_LOD(_SolHauteur, sampler_LinearClamp, (xz - _SolCadre.xy) * _SolCadre.z, 0).r;
                float ciel = 0, haut = 0, poids = 0;
                for (int k = 0; k < 12; k++)
                {
                    float t = (k + 0.5) * TWO_PI / 12, pire = 0;
                    float2 d = float2(cos(t), sin(t));
                    for (int j = 1; j <= 9; j++)
                    {
                        float r = 0.8 * j * (1 + j * 0.22);
                        float h = SAMPLE_TEXTURE2D_LOD(_Hauteurs, sampler_LinearClamp, i.uv + d * r * _Cadre.z, 0).r - sol;
                        pire = max(pire, h / r);
                        float w = exp(-r * r / 90);
                        haut += max(h, 0) * w; poids += w;
                    }
                    ciel += 1 / (1 + pire * pire); // le carré du cosinus de l'horizon : la part d'un sol plat éclairé par ce quartier
                }
                return float4(ciel / 12, min(haut / poids * 1.7, 14), sol, 1);
            }
            ENDHLSL
        }
    }
}
