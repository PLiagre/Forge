// Un trait posé sur le sol, en mode construction : le contour d'une parcelle. Son ruban garde deux pixels au moins, si loin qu'on
// soit ; il passe derrière une maison, et se devine encore à travers.
Shader "Forge/Montagne/Trait"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent" }
        HLSLINCLUDE
        #pragma target 4.5
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        float _Force, _Large, _Cache; // sa présence, sa largeur en fois celle d'une parcelle, ce qui s'en devine derrière un mur
        struct Entree { float3 position : POSITION; float4 cote : TEXCOORD0; half4 teinte : COLOR; };
        struct Passage { float4 clip : SV_POSITION; half4 teinte : COLOR; half bord : TEXCOORD0; };
        Passage Sommet(Entree e)
        {
            Passage o; float loin = distance(e.position, _WorldSpaceCameraPos), demi = max(0.13, loin * 0.0011) * _Large;
            float3 p = e.position + float3(e.cote.x, 0, e.cote.y) * demi; p.y += loin * 0.0012;
            o.clip = TransformWorldToHClip(p); o.teinte = e.teinte; o.bord = e.cote.z; return o;
        }
        half4 Teindre(Passage i, half part) { half a = i.teinte.a * _Force * part * smoothstep(1, 0.55, abs(i.bord)); return half4(i.teinte.rgb * i.teinte.rgb, a); }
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
