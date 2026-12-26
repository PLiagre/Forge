// La rivière : un torrent de montagne peu profond. On y voit son lit près des bords, le ciel au milieu ; l'eau file, se ride et
// blanchit sur les hauts-fonds ; en hiver la glace prend les rives. Dessinée après la brume, elle s'embrume elle-même.
Shader "Forge/Montagne/Eau"
{
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent-50" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Blend SrcAlpha OneMinusSrcAlpha, Zero One
            ZWrite Off Cull Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex Sommet
            #pragma fragment Pixel
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include "SolDeMontagne.hlsl"
            #include "Brume.hlsl"
            struct Entree { float3 position : POSITION; float2 cours : TEXCOORD0; };
            struct Passage { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; float2 cours : TEXCOORD1; };
            Passage Sommet(Entree e) { Passage o; o.monde = e.position; o.cours = e.cours; o.clip = TransformWorldToHClip(e.position); return o; }

            // Deux trains de rides emportés par le courant, l'un rattrapant l'autre.
            half2 Rides(float2 c, float t, out half ecume)
            {
                half4 a = Bruit(float2(c.x * 1.2, c.y * 0.55 - t * 1.5), 5.2), b = Bruit(float2(c.y * 0.6 - t * 1.05, c.x * 1.3), 2.3), l = Bruit(float2(c.x, c.y * 0.4 - t * 0.7), 19);
                ecume = a.b * 0.5 + b.g * 0.5;
                return (a.gb - 0.5) * 0.55 + (b.ga - 0.5) * 0.5 + (l.rg - 0.5) * 0.4;
            }

            half4 Pixel(Passage i) : SV_Target
            {
                float3 p = i.monde, vers = _WorldSpaceCameraPos - p; float loin = length(vers); vers /= loin;
                float fond = p.y - HauteurLisse(p.xz);
                clip(fond + 0.01);
                half ecume; half2 r = Rides(i.cours, _MontVent.w, ecume);
                half calme = saturate(1.35 - loin / 260);
                half3 n = normalize(half3(r.x * 0.5 * calme, 1, r.y * 0.5 * calme));
                Light soleil = GetMainLight(TransformWorldToShadowCoord(p));
                half ombre = lerp(soleil.shadowAttenuation, 1, GetMainLightShadowFade(p));
                half3 lumiere = SampleSH(half3(0, 1, 0)) + soleil.color * ombre * saturate(soleil.direction.y);

                // Le lit : des galets bruns, que l'eau verdit puis avale.
                half4 galets = Bruit(p.xz + vers.xz * fond * 0.5, 1.9), larges = Bruit(p.xz, 9);
                half3 lit = lerp(half3(0.075, 0.062, 0.044), half3(0.235, 0.215, 0.18), saturate(galets.b * 0.75 + larges.g * 0.35 - 0.1));
                half3 reste = exp(-max(fond, 0) * half3(2.6, 1.35, 1.6));
                half3 corps = (lerp(half3(0.012, 0.030, 0.030), lit, reste)) * lumiere;
                half fresnel = 0.02 + 0.98 * pow(1 - saturate(dot(n, vers)), 5);
                half3 reflet = GlossyEnvironmentReflection(reflect(-vers, n), 0.12, 1) * 0.5; // les rives et les monts cachent le bas du ciel
                half3 demi = normalize(soleil.direction + vers);
                half3 eclat = soleil.color * ombre * pow(saturate(dot(n, demi)), 420) * 9;
                half3 c = lerp(corps, reflet, fresnel) + eclat;

                // L'écume, là où l'eau est mince et vive.
                half blanche = smoothstep(0.7, 0.86, ecume + 0.22 * smoothstep(0.5, 0.08, fond) + 0.2 * (larges.r - 0.5)) * calme;
                c = lerp(c, lumiere * half3(0.72, 0.76, 0.78), blanche * 0.75);
                // La glace et la neige des rives ; elle avance par langues.
                half glace = _MontNeige.x * smoothstep(0.62, 0.3, fond + (larges.r - 0.5) * 0.9 + (galets.r - 0.5) * 0.2);
                half3 gel = lerp(half3(0.34, 0.43, 0.47), half3(0.74, 0.78, 0.83), smoothstep(0.35, 0.75, larges.g * 0.6 + galets.g * 0.4 + glace * 0.25));
                c = lerp(c, gel * lumiere * 0.92, smoothstep(0.35, 0.6, glace));

                half4 b = Embrumer(_WorldSpaceCameraPos, -vers * loin, false);
                return half4(Palir(c) * b.a + b.rgb, smoothstep(0, 0.07, fond));
            }
            ENDHLSL
        }
    }
}
