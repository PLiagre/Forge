// Ce que la main du joueur trace au sol : un rond sous chaque homme, des traits, des surfaces. Tout épouse le terrain. Un ourlet sombre borde les traits : ils se lisent sur l'herbe comme sur la neige. Un corps qui les couvre les cache ;
// l'herbe, elle, les laisse deviner.
Shader "Forge/Bataille/Marques"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent+30" }
        HLSLINCLUDE
        #pragma target 4.5
        #include "../../Montagne/Shaders/SolDeMontagne.hlsl"
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
        struct Marque { float4 forme, trace, couleur, leve; }; // un trait : ses deux bouts ; sa demi-largeur, ses points d'écran au moins, son motif, où en est son compte de mètres ; en l'air, l'altitude de ses deux bouts, puis 1. Un rond : son milieu, son rayon ; ce qui le lève
        StructuredBuffer<Marque> _Marques; float _MarqueRonde, _PointDEcran, _HeureDesMarques;
        #define LONG 16
        #define LARGE 4
        struct Passage { float4 clip : SV_POSITION; float2 dedans : TEXCOORD0; float2 metres : TEXCOORD1; nointerpolation float4 couleur : TEXCOORD2; nointerpolation float3 motif : TEXCOORD3; float bord : TEXCOORD4; };
        static const float2 COINS_DU_CARRE[6] = { float2(0, 0), float2(1, 1), float2(1, 0), float2(0, 0), float2(0, 1), float2(1, 1) };

        float3 AuSol(float2 xz, float leve) { return float3(xz.x, HauteurDuSol(xz) + leve + 0.05 + _MontNeige.y * 0.8, xz.y); }

        Passage Sommet(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
        {
            Passage o = (Passage)0; Marque m = _Marques[rang]; o.couleur = m.couleur; float3 p;
            if (_MarqueRonde > 0.5)
            {
                float2 c = COINS_DU_CARRE[sommet] * 2 - 1; float3 milieu = AuSol(m.forme.xy, m.leve.x); float r = max(m.forme.z, length(_WorldSpaceCameraPos - milieu) * _PointDEcran * 1.7); p = AuSol(m.forme.xy + c * r, m.leve.x); o.dedans = c; o.metres = r; o.motif = float3(m.forme.w, 0, 1);
            }
            else
            {
                uint carre = sommet / 6; float2 c = (float2(carre % LONG, carre / LONG) + COINS_DU_CARRE[sommet % 6]) / float2(LONG, LARGE); float2 a = m.forme.xy, b = m.forme.zw, sens = b - a; float loin = max(1e-3, length(sens)); sens /= loin; float2 milieu = lerp(a, b, c.x);
                bool enLAir = m.leve.z > 0.5; float haut = lerp(m.leve.x, m.leve.y, c.x); p = enLAir ? float3(milieu.x, haut, milieu.y) : AuSol(milieu, 0);
                float point_ = _PointDEcran * length(_WorldSpaceCameraPos - p), net = max(m.trace.x, m.trace.y * 0.5 * point_), demi = net + (abs(m.trace.z - 2) < 0.5 ? 0 : max(1.3 * point_, 0.03)); float v = c.y * 2 - 1; if (m.trace.z > 2.5) v *= 1 - c.x; // une pointe
                float2 ou = milieu + float2(sens.y, -sens.x) * v * demi; p = enLAir ? float3(ou.x, haut, ou.y) : AuSol(ou, 0); o.dedans = float2(c.x, v); o.metres = float2(m.trace.w + c.x * loin, demi); o.motif = float3(m.trace.z, loin, net / demi);
            }
            o.clip = TransformWorldToHClip(p); o.bord = distance(p, _WorldSpaceCameraPos); return o;
        }

        half4 Pixel(Passage i) : SV_Target
        {
            half a, ourlet = 0; float point_ = max(1e-4, i.bord * _PointDEcran);
            if (_MarqueRonde > 0.5)
            {
                float r = length(i.dedans), net = max(0.03, 1.2 * point_ / i.metres.x); half plein = smoothstep(1, 1 - net, r), anneau = plein * smoothstep(0.52, 0.72, r); a = i.motif.x > 0.5 ? anneau * 0.75 + plein * 0.16 : plein * 0.62;
            }
            else if (i.motif.x > 2.5) { float dedans = 1 - abs(i.dedans.y) / max(1e-3, 1 - i.dedans.x); ourlet = 1; a = smoothstep(0.02, 0.22, dedans) * smoothstep(0.02, 0.10, i.dedans.x); } // la pointe d'une flèche
            else if (i.motif.x > 1.5) a = (0.15 + 0.5 * pow(saturate(i.dedans.y * 0.5 + 0.5), 3)) * saturate(min(i.dedans.x, 1 - i.dedans.x) * i.motif.y / 0.8); // une surface, plus vive devant
            else
            {
                float v = abs(i.dedans.y), net = max(0.10, 1.0 * point_ / i.metres.y); a = smoothstep(i.motif.z + net * 0.5, i.motif.z - net * 0.5, v); ourlet = smoothstep(1, i.motif.z, v);
                if (i.motif.x > 0.5) { float pas_ = max(2.4, point_ * 16), t = frac((i.metres.x - _HeureDesMarques * 2.2) / pas_), doux = 1.2 * point_ / pas_; half la = smoothstep(0, doux, t) * smoothstep(0.58, 0.58 - doux, t); a *= la; ourlet *= la; } // des tirets, qui vont où l'ordre mène
            }
            // Ce qui la couvre de peu, l'herbe ou une chaussure, la laisse deviner ; un corps ou une colline, non.
            float devant = LinearEyeDepth(i.clip.z, _ZBufferParams) - LinearEyeDepth(SampleSceneDepth(i.clip.xy / _ScaledScreenParams.xy), _ZBufferParams), large = 0.12 + i.bord * 0.004;
            half cache = devant < large ? 1 : 0.42 * (1 - smoothstep(0.55 + large, 1.3 + large * 2, devant)); a *= cache * i.couleur.a; ourlet *= cache * i.couleur.a * 0.42; half opaque = a + (1 - a) * ourlet; clip(opaque - 0.004);
            Light s = GetMainLight(); half clair = max(0.35, dot(SampleSH(half3(0, 1, 0)) + s.color * saturate(s.direction.y) * 0.32, half3(0.3, 0.5, 0.2))); return half4((i.couleur.rgb * a + half3(0.012, 0.010, 0.008) * (1 - a) * ourlet) * clair, opaque);
        }
        ENDHLSL
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Blend One OneMinusSrcAlpha, Zero One
            ZWrite Off ZTest Always Cull Off
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Pixel
            ENDHLSL
        }
    }
}
