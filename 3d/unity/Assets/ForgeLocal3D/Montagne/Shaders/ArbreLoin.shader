// Un arbre vu de loin : un carré tourné vers la caméra, qui porte le cliché le plus proche de la direction d'où on le regarde.
// `Foret` range huit azimuts pour deux hauteurs de vue par rangée ; un feuillu a deux rangées, avec et sans ses feuilles.
Shader "Forge/Montagne/Arbre lointain"
{
    Properties
    {
        [NoScaleOffset] _Cliches("Clichés, découpe en alpha", 2D) = "black" {}
        [NoScaleOffset] _ClichesNormales("Normales, lumière en alpha", 2D) = "bump" {}
    }
    SubShader
    {
        Tags { "RenderType" = "TransparentCutout" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest" }
        Cull Off

        HLSLINCLUDE
        #pragma target 4.5
        #include "Feuillage.hlsl"
        TEXTURE2D(_Cliches); SAMPLER(sampler_Cliches);
        TEXTURE2D(_ClichesNormales);
        float4 _ClichesCadre;   // un sur le nombre de colonnes ; un sur le nombre de rangées ; côté d'une case, en pixels ; libre
        float4 _Loin;           // où les arbres proches laissent la place : début et fin du fondu, en mètres
        float _Premier;

        struct Passage
        {
            float4 clip : SV_POSITION;
            float3 monde : TEXCOORD0;
            float2 uv : TEXCOORD1;
            nointerpolation float4 arbre : TEXCOORD2;  // hasard, essence, fondu, rangée nue plus bas (0 sans)
            nointerpolation float2 tour : TEXCOORD3;
            half jour : TEXCOORD4; // la lumière qui reste à cette hauteur
            float retrait : TEXCOORD5; // de combien ce point est derrière la carte qui porte l'ombre de son arbre
        };

        // Tourné vers la caméra ; pour son ombre, vers le soleil.
        Passage Vers(uint sommet, uint rang, bool ombre, float3 soleil)
        {
            Passage o = (Passage)0;
            ArbrePlante a = _Arbres[(uint)_Premier + rang];
            uint essence = (uint)a.marque; float4 forme = _EssenceForme[essence];
            float3 milieu = a.ou + float3(0, forme.x * a.taille, 0), vers = _WorldSpaceCameraPos - milieu;
            float loin = length(vers); vers /= max(loin, 0.01);
            float fondu = saturate((loin - _Loin.x * (0.6 + 0.4 * a.taille)) / max(1, _Loin.y - _Loin.x));
            if (fondu <= 0) { o.clip = float4(2, 2, 2, 1); return o; }
            if (ombre) vers = soleil;
            // Face à la caméra, debout : son haut reste dans le plan de la verticale.
            float3 droite = normalize(float3(vers.z, 0, -vers.x) + float3(1e-5, 0, 0)), haut = cross(vers, droite);
            float2 coin = float2(sommet == 1 || sommet == 2 || sommet == 4 ? 1 : -1, sommet == 2 || sommet == 4 || sommet == 5 ? 1 : -1);
            o.monde = milieu + (droite * coin.x + haut * coin.y) * forme.y * a.taille;
            // L'azimut d'où on le voit, dans son repère à lui.
            float3 local = Tourner(vers, float2(a.tour.x, -a.tour.y));
            float colonne = fmod(floor(atan2(local.x, local.z) / TWO_PI * 8 + 8.5), 8) + (vers.y > 0.42 ? 8 : 0);
            o.uv = (float2(colonne, forme.z) + coin * 0.5 + 0.5) * _ClichesCadre.xy;
            o.jour = JourDuBois(coin.y * 0.5 + 0.5, Serre(a));
            o.arbre = float4(Hasard(a), essence, fondu >= 1 ? 2 : fondu, _EssenceRoux[essence].a > 0.5 ? _ClichesCadre.y : 0);
            o.tour = a.tour; o.retrait = dot(milieu - o.monde, _MainLightPosition.xyz);
            o.clip = TransformWorldToHClip(o.monde);
            return o;
        }

        Passage Dresser(uint sommet : SV_VertexID, uint rang : SV_InstanceID) { return Vers(sommet, rang, false, 0); }

        // Le cliché, feuillu ou nu selon la place : un arbre se dégarnit par plaques.
        half4 Lire(Passage i, out half4 normale)
        {
            float2 uv = i.uv;
            half4 b = Bruit(i.monde.xy + i.monde.zz * 0.7 + i.arbre.x * 17, 3.1);
            if (i.arbre.w > 0 && b.g * 0.6 + frac(i.arbre.x * 3.7) * 0.4 >= _MontArbres.x) uv.y += i.arbre.w;
            half4 c = SAMPLE_TEXTURE2D(_Cliches, sampler_Cliches, uv);
            normale = SAMPLE_TEXTURE2D(_ClichesNormales, sampler_Cliches, uv);
            normale /= max(c.a, 0.02); c.rgb /= max(c.a, 0.02);
            float2 q = i.uv / _ClichesCadre.xy * _ClichesCadre.z;
            c.a *= 1 + max(0, 0.5 * log2(max(dot(ddx(q), ddx(q)), dot(ddy(q), ddy(q))))) * 0.55;
            return c;
        }
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Dresser
            #pragma fragment Pixel
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            half4 Pixel(Passage i) : SV_Target
            {
                Tamiser(i.clip, i.arbre.z);
                half4 g, c = Lire(i, g);
                clip(c.a - 0.4);
                half3 n = normalize(Tourner(g.xyz * 2 - 1, i.tour));
                half3 couleur = Saisonner(c.rgb, i.arbre.x, (uint)i.arbre.y, 0.5);
                Blanchir(couleur, n, i.monde, i.arbre.x, g.a * i.jour, i.jour);
                // L'ombre se lit devant sa propre carte : plus loin, elle le couperait en deux.
                // Celle d'un voisin dont la couronne touche la sienne le couperait aussi, d'un trait : elle se lit donc à deux
                // profondeurs tirées dans l'épaisseur de l'arbre, et le trait devient un dégradé.
                float tirage = Tamis(i.clip), devant = max(0, i.retrait) + 0.8, epais = _EssenceForme[(uint)i.arbre.y].y * 0.9;
                half ombre = MainLightRealtimeShadow(TransformWorldToShadowCoord(i.monde + _MainLightPosition.xyz * (devant + epais * tirage * 0.5)));
                ombre = (ombre + MainLightRealtimeShadow(TransformWorldToShadowCoord(i.monde + _MainLightPosition.xyz * (devant + epais * (tirage + 1) * 0.5)))) * 0.5;
                ombre = lerp(ombre, 1, GetMainLightShadowFade(i.monde));
                return half4(EclairerFeuillage(Palir(couleur) * lerp(0.4, 1, i.jour), n, i.monde, g.a * i.jour, ombre), 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ColorMask 0
            HLSLPROGRAM
            #pragma vertex SommetOmbre
            #pragma fragment Rien
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"
            float3 _LightDirection;
            Passage SommetOmbre(uint sommet : SV_VertexID, uint rang : SV_InstanceID)
            {
                Passage o = Vers(sommet, rang, true, _LightDirection);
                if (o.arbre.z > 0) o.clip = ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(o.monde, _LightDirection, _LightDirection)));
                return o;
            }
            half4 Rien(Passage i) : SV_Target { half4 g; clip(Lire(i, g).a - 0.4); return 0; }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ColorMask R
            HLSLPROGRAM
            #pragma vertex Dresser
            #pragma fragment Profondeur
            half Profondeur(Passage i) : SV_Target { Tamiser(i.clip, i.arbre.z); half4 g; clip(Lire(i, g).a - 0.4); return i.clip.z; }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            HLSLPROGRAM
            #pragma vertex Dresser
            #pragma fragment Normale
            half4 Normale(Passage i) : SV_Target { Tamiser(i.clip, i.arbre.z); half4 g; clip(Lire(i, g).a - 0.4); return half4(normalize(Tourner(g.xyz * 2 - 1, i.tour)), 0); }
            ENDHLSL
        }
    }
}
