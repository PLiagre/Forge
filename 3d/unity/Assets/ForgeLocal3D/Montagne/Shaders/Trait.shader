// Un trait posé sur le sol, en mode construction : le contour d'une parcelle. Son ruban garde deux pixels au moins, si loin qu'on
// soit ; il passe derrière une maison, et se devine encore à travers. Le contour de ce qu'on survole ou choisit est bordé d'encre :
// clair sur la neige, il se lirait mal.
Shader "Forge/Montagne/Trait"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent" }
        HLSLINCLUDE
        #pragma target 4.5
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        float _Force, _Large, _Cache, _Encre; // sa présence, sa largeur en fois celle d'une parcelle, ce qui s'en devine derrière un mur, la force de l'encre qui le borde des deux côtés
        struct Entree { float3 position : POSITION; float4 cote : TEXCOORD0; half4 teinte : COLOR; };
        struct Passage { float4 clip : SV_POSITION; half4 teinte : COLOR; half bord : TEXCOORD0; };
        Passage Sommet(Entree e)
        {
            Passage o; float loin = distance(e.position, _WorldSpaceCameraPos), demi = max(0.13, loin * 0.0011) * _Large;
            float3 p = e.position + float3(e.cote.x, 0, e.cote.y) * demi; p.y += loin * 0.0012;
            o.clip = TransformWorldToHClip(p); o.teinte = e.teinte; o.bord = e.cote.z; return o;
        }
        half4 Teindre(Passage i, half part)
        {
            half cote = abs(i.bord), a = i.teinte.a * _Force * part * smoothstep(1, lerp(0.55, 0.85, _Encre), cote);
            return half4(lerp(i.teinte.rgb * i.teinte.rgb, half3(0.012, 0.009, 0.007), _Encre * smoothstep(0.5, 0.65, cote)), a);
        }
        ENDHLSL
        Pass
        {
            Name "Devant"
            Tags { "LightMode" = "UniversalForward" }
            Blend SrcAlpha OneMinusSrcAlpha, Zero One
            ZWrite Off ZTest LEqual Cull Off
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Pixel
            half4 Pixel(Passage i) : SV_Target { return Teindre(i, 1); }
            ENDHLSL
        }
        Pass
        {
            Name "Derriere"
            Tags { "LightMode" = "SRPDefaultUnlit" }
            Blend SrcAlpha OneMinusSrcAlpha, Zero One
            ZWrite Off ZTest Greater Cull Off
            HLSLPROGRAM
            #pragma vertex Sommet
            #pragma fragment Pixel
            half4 Pixel(Passage i) : SV_Target { return Teindre(i, _Cache); }
            ENDHLSL
        }
    }
}
