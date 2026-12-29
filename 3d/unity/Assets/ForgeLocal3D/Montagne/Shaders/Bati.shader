// Tout le bâti de la ville de montagne : un maillage fondu par bâtiment, un seul matériau. Chaque sommet dit sa matière
// (le rang dans deux tableaux de textures), sa teinte, son usure, sa hauteur au-dessus du sol (`SommetDuBati`).
Shader "Forge/Montagne/Bati"
{
    Properties
    {
        [NoScaleOffset] _Couleur("Couleurs, hauteur en alpha", 2DArray) = "" {}
        [NoScaleOffset] _Relief("Normales, rugosité, occlusion", 2DArray) = "" {}
        _RangDuVerre("Rang du verre", Float) = 13
        _RangDesCouleurs("Rang des étoffes et des denrées", Float) = 16
        _RangDuChaume("Rang du chaume", Float) = 11
        _RangDuRemplage("Rang des moellons", Float) = 5
        _Montee("En chantier, hauteur des murs, du bois, de la couverture ; 1 si les murs sont pleins", Vector) = (100000, 100000, 100000, 0)
        _Feu("Brûlé, de combien son haut est rompu, la suie, la braise, les flammes du dedans ou, négatif, son âge", Vector) = (0, 0, 0, 0)
        _Vue("Peinte par une vue du plan, sa teinte ; 1 si elle l'est", Vector) = (0, 0, 0, 0)
        [HideInInspector] _Faces("Faces cachées", Float) = 2
        [HideInInspector] _Presence("Ce qui paraît d'une charrette qui roule, de 0 à 1", Float) = 1
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }

        HLSLINCLUDE
        #pragma target 4.5
        #include "Montagne.hlsl"

        TEXTURE2D_ARRAY(_Couleur); SAMPLER(sampler_Couleur);
        TEXTURE2D_ARRAY(_Relief); SAMPLER(sampler_Relief);
        float4 _BatiCouches[32]; // un sur la taille du carreau ; gain de la couleur ; neige retenue ; part du second tirage, ou 2 pour un mur de pierres
        CBUFFER_START(UnityPerMaterial)
        float _RangDuVerre, _RangDesCouleurs, _RangDuChaume, _RangDuRemplage, _Faces, _Presence;
        float4 _Montee, _Feu, _Vue;
        CBUFFER_END
        float _BatiGroupes[32];  // d'une matière : 0, elle fait les murs ; 1, le bois et les ferrures ; 2, la couverture

        // Ce qui reste au-dessus d'un point avant le haut de ce qui se voit : un bâtiment en chantier s'arrête à la hauteur où ses murs, son
        // bois et sa couverture sont montés ; le feu rompt ce haut, chaque aplomb du sol à une hauteur à lui.
        float Reste(float3 p, half couche)
        {
            float haut = _Montee[(uint)_BatiGroupes[(uint)(couche * 255 + 0.5)]];
            if (_Feu.x > 0) haut += _Feu.x * (BruitNiveau(p.xz, 4.3, 0).r * 2.6 + BruitNiveau(p.xz + 7, 1.1, 0).g * 1.2 - 1.9);
            return haut - p.y;
        }
        void Decouvrir(float3 p, half couche)
        {
            #if defined(_CHANTIER)
            clip(Reste(p, couche));
            #endif
        }
        // Ce qui roule paraît peu à peu au bout d'une route, par le même tamis que deux niveaux de détail.
        void Paraitre(float4 ecran)
        {
            #if defined(_ROULE)
            clip(_Presence > 0.999 ? 1 : _Presence - Tamis(ecran));
            #endif
        }

        struct Entree
        {
            float3 position : POSITION;
            half4 normale : NORMAL;
            half4 teinte : COLOR;
            float2 uv : TEXCOORD0;
            half4 etat : TEXCOORD1;
            half4 lieu : TEXCOORD2;
            UNITY_VERTEX_INPUT_INSTANCE_ID
        };
        struct Passage
        {
            float4 clip : SV_POSITION;
            float3 monde : TEXCOORD0;
            half3 normale : TEXCOORD1;
            half4 teinte : TEXCOORD2;
            float3 uv : TEXCOORD3;               // en mètres ; hauteur au-dessus du sol
            nointerpolation half4 etat : TEXCOORD4;
            nointerpolation half2 lieu : TEXCOORD5;
            UNITY_VERTEX_INPUT_INSTANCE_ID
            UNITY_VERTEX_OUTPUT_STEREO
        };

        // Une feuille de jardin ou de vigne qui tombe à l'automne : `details.CADUQUE` en est l'usure, et sa variation dit son jour.
        bool Caduque(half4 etat) { return abs(etat.x * 255 - _RangDesCouleurs) < 0.5 && abs(etat.z - 0.9) < 0.02; }

        // Une bête : `betes.VIVE` et `betes.LENTE` en sont l'usure. Rend 2 pour la volaille et le chien, 1 pour le bétail, 0 pour tout le reste.
        int Bete(half4 etat) { if (abs(etat.x * 255 - _RangDesCouleurs) > 0.5) return 0; return abs(etat.z - 0.75) < 0.01 ? 2 : abs(etat.z - 0.8) < 0.01 ? 1 : 0; }

        // Ce qui bouge d'une bête. `part`, son « intérieur » : jusqu'à la moitié sa tête, de la nuque au museau ; au-delà sa queue, de la racine
        // au bout. L'instant vient de l'endroit : deux voisines ne lèvent pas la tête ensemble, et tous les sommets d'une tête bougent d'un
        // seul bloc. Elle part toujours de sa pose vers le haut : un museau n'entre pas en terre.
        float3 Vivre(float3 p, half part, bool vive)
        {
            float t = _MontVent.w, a = dot(p.xz, vive ? float2(3.1, 2.3) : float2(0.6, 0.8)); float2 cote; sincos(a * 1.3, cote.x, cote.y);
            if (part < 0.5)
            {
                half w = part * 2.04; float leve = vive ? saturate(sin(t * 2.6 + a) * 2.5 - 0.6) * saturate(sin(t * 0.53 + a * 1.7) * 4 + 1.2) : smoothstep(-0.1, 0.95, sin(t * 0.47 + a));
                p.y += w * (leve * (vive ? 0.045 : 0.09) + (vive ? 0 : 0.006 * (1 - leve) * (1 + sin(t * 7.3 + a)))); // en bas, elle mâche
                p.xz += cote * (w * sin(t * (vive ? 1.1 : 0.31) + a * 2.3) * (vive ? 0.012 : 0.035));
            }
            else p.xz += cote * ((part - 0.5) * 2.04 * sin(t * (vive ? 9 : 2.1) + a) * saturate(sin(t * (vive ? 0.7 : 0.23) + a * 1.9) * 3 + 1) * (vive ? 0.06 : 0.1));
            return p;
        }

        // Un sommet dans le monde. Une étoffe y suit le vent : elle s'écarte de son attache, ondule et retombe ; son « intérieur » dit de
        // combien. Ses deux faces bougent ensemble, et sa normale suit l'onde.
        float3 Placer(Entree e, out half3 n)
        {
            float3 p = TransformObjectToWorld(e.position); n = TransformObjectToWorldNormal(e.normale.xyz);
            if (abs(e.etat.x * 255 - _RangDesCouleurs) > 0.5) return p;
            // Tombée, ses sommets se rejoignent tous au même point : il n'en reste rien.
            if (Caduque(e.etat) && e.etat.y * 0.98 + 0.01 > _MontArbres.x) return float3(0, -10000, 0);
            half souple = e.etat.w; if (souple < 0.004) return p; int bete = Bete(e.etat); if (bete > 0) return Vivre(p, souple, bete > 1);
            // Un glaçon, à son usure entière : ce nombre dit alors à quelle distance de l'égout il pend. Il s'allonge avec la neige et
            // rentre avec elle, chacun à son heure.
            if (e.etat.z > 0.99) { p.y += souple * (1 - saturate(_MontNeige.x * 1.9 - 0.35 - 0.45 * frac(p.x * 1.73 + p.z * 2.31))); return p; }
            half sens = dot(n, half3(0.83, 0.17, 0.53)) < 0 ? -1 : 1; half3 d = n * sens;
            float t = _MontVent.w, force = _MontVent.z * 1.4 * souple, rafale = 0.6 + 0.4 * sin(t * 0.9 + dot(p.xz, float2(0.11, 0.07)));
            static const float3 K1 = float3(1.9, 0.9, 1.5), K2 = float3(3.4, 1.7, 2.6);
            float a = dot(p, K1) - t * 5.2, b = dot(p, K2) - t * 8.3, amplitude = force * 0.17 * rafale;
            float3 pente = amplitude * (0.65 * cos(a) * K1 + 0.35 * cos(b) * K2);
            p += d * amplitude * (0.65 * sin(a) + 0.35 * sin(b)) + float3(_MontVent.x, 0, _MontVent.y) * force * 0.2 * rafale * abs(d.x * _MontVent.x + d.z * _MontVent.y);
            n = normalize(n - sens * (pente - d * dot(pente, d)));
            return p;
        }
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Cull [_Faces]
            HLSLPROGRAM
            #pragma multi_compile_local _ _CHANTIER _ROULE
            #pragma vertex Sommet
            #pragma fragment Pixel
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #pragma multi_compile_fragment _ _SCREEN_SPACE_OCCLUSION
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile _ _FORWARD_PLUS
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            #pragma multi_compile_instancing

            Passage Sommet(Entree e)
            {
                Passage o = (Passage)0;
                UNITY_SETUP_INSTANCE_ID(e);
                UNITY_TRANSFER_INSTANCE_ID(e, o);
                o.monde = Placer(e, o.normale);
                o.clip = TransformWorldToHClip(o.monde);
                o.teinte = half4(SRGBToLinear(e.teinte.rgb), e.teinte.a);
                o.uv = float3(e.uv, e.lieu.x * 10);
                o.etat = e.etat;
                o.lieu = e.lieu.yz;
                return o;
            }

            half4 Pixel(Passage i, bool devant : SV_IsFrontFace) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i);
                FondreLeNiveau(i.clip); Decouvrir(i.monde, i.etat.x); Paraitre(i.clip);
                uint c = (uint)(i.etat.x * 255 + 0.5);
                #if defined(_CHANTIER)
                half dedans = i.etat.w; i.etat.w = 0; // personne n'y a encore allumé de feu
                // L'envers d'un mur plein se voit par le haut de l'arase : on y montre son remplage, sur le plan où il s'arrête. Celui d'un
                // mur creux est sa face de dedans.
                if (!devant && _Montee.w > 0.5 && _BatiGroupes[c] < 0.5)
                {
                    float3 o = _WorldSpaceCameraPos; float dessus = o.y - _Montee.x; if (dessus > 0) i.monde = o + (i.monde - o) * saturate(dessus / max(1e-3, o.y - i.monde.y));
                    c = (uint)_RangDuRemplage; i.uv.xy = i.monde.xz; i.normale = half3(0, 1, 0); i.teinte = half4(0.5, 0.48, 0.44, 0.8);
                }
                else if (!devant) i.normale = -i.normale;
                #endif
                float4 r = _BatiCouches[c];
                float2 uv = i.uv.xy * r.x;
                half4 image = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, uv, c);
                half4 relief = SAMPLE_TEXTURE2D_ARRAY(_Relief, sampler_Relief, uv, c);
                [branch] if (r.w > 1.5)
                {
                    // Un mur de pierres garde ses joints : une autre plage de la même image prend la place par grandes taches, et la pierre
                    // la plus haute l'emporte au bord. De loin, aucune ne revient à pas compté ; de près, la forme du mur est taillée sur son
                    // image, qui reste seule.
                    float2 uv2 = uv + float2(0.37, 0.59);
                    half4 autre = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, uv2, c), relief2 = SAMPLE_TEXTURE2D_ARRAY(_Relief, sampler_Relief, uv2, c);
                    half part = saturate((Bruit(PlanDuMur(i.monde), 27).r - 0.5) * 8 + 0.5 + (autre.a - image.a) * 1.4) * smoothstep(10, 24, distance(i.monde, _WorldSpaceCameraPos));
                    image = lerp(image, autre, part); relief = lerp(relief, relief2, part);
                }
                else if (abs(r.w) > 0.01)
                {
                    float2 uv2 = (r.w > 0 ? uv.yx : uv) * 0.43 + i.lieu.x * 5.3;
                    half4 autre = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, uv2, c);
                    image.rgb = lerp(image.rgb, autre.rgb, abs(r.w));
                }
                // Une feuille jaunit avant de tomber. Son vert la dit : une fleur ou un fruit garde sa couleur.
                bool feuille = Caduque(i.etat);
                [branch] if (feuille)
                {
                    half vert = saturate((image.g * 1.06 - max(image.r, image.b)) * 14), clarte = dot(image.rgb, half3(0.3, 0.6, 0.1)), verdeur = saturate((_MontArbres.y + (frac(i.etat.y * 5.17) - 0.5) * 0.45) * 1.6);
                    image.rgb = lerp(image.rgb, lerp(half3(0.23, 0.085, 0.03), half3(0.46, 0.27, 0.06), frac(i.etat.y * 3.7)) * clarte * 5.6, vert * (1 - verdeur));
                }
                half variation = i.etat.y, usure = feuille || Bete(i.etat) > 0 ? 0 : i.etat.z, interieur = c == (uint)_RangDesCouleurs ? 0 : i.etat.w, hauteur = i.uv.z;
                half3 nGrand = normalize(i.normale);

                Matiere m = (Matiere)0; m.plancher = c == (uint)_RangDesCouleurs ? 0.62 : 0; // une toile est mince : la lumière la traverse
                m.couleur = image.rgb * r.y * i.teinte.rgb * lerp(0.8, 1.2, variation);
                m.normale = NormaleDeTexture(relief.xy, nGrand, i.monde, uv, 1.0);
                m.rugosite = 0.4 + 0.6 * relief.z; // rien ici n'est verni
                m.occlusion = relief.w * (0.3 + 0.7 * i.teinte.a); // l'ombre d'un contact n'est jamais noire

                // L'âge : des nuages lents, la terre qui rejaillit au pied des murs, les coulures sous les saillies, les
                // arêtes que les mains et le vent ont blanchies.
                float3 ici = i.monde;
                #if defined(_ROULE)
                ici = TransformWorldToObject(ici); // ce qui roule emporte sa patine
                #endif
                float2 plan = PlanDuMur(ici) + i.lieu.x * 37;
                half4 nuage = Bruit(plan, 9), grain = Bruit(plan, 1.9);
                half vertical = saturate(1 - abs(nGrand.y) * 1.6);
                m.couleur *= lerp(0.78, 1.12, nuage.r * 0.65 + nuage.g * 0.35);
                half pied = saturate(1 - hauteur / (0.5 + 0.9 * nuage.g)) * vertical;
                m.couleur = lerp(m.couleur, m.couleur * half3(0.50, 0.43, 0.36), pied * (0.45 + 0.55 * grain.g));
                half coulure = Bruit(float2(plan.x * 1.0, plan.y * 0.06), 3.1).g;
                m.couleur *= 1 - 0.3 * vertical * smoothstep(0.55, 0.85, coulure) * (1 - i.teinte.a * 0.6);
                m.couleur = lerp(m.couleur, m.couleur * 1.4 + 0.008, usure * smoothstep(0.35, 0.75, grain.g) * 0.7);

                half exposition = Exposition(i.monde, grain.r);
                half neige = CouvertureDeNeige(i.monde, nGrand.y, m.normale.y, 1 - image.a, r.z * smoothstep(0.3, 0.62, i.teinte.a), exposition); // rien ne tient au fond d'un joint
                #if defined(_ROULE)
                neige = 0; // ses cahots la secouent
                #endif
                // Une vitre s'éclaire du dedans, selon l'heure et la maison ; le fond d'une échoppe aussi, plus doucement.
                bool verre = c == (uint)_RangDuVerre;
                half feu = frac(variation * 7.13 + i.lieu.x * 3.7);
                // Une pièce éclairée ne l'est pas également : la lumière vient d'un foyer, plus bas et d'un côté.
                half lueur = 0.45 + 0.9 * Bruit(i.uv.xy + variation * 5, 1.9).r;
                half allume = verre ? smoothstep(0.42, 0.6, feu) * image.a * (0.35 + 0.9 * feu) * lueur : i.teinte.a * i.teinte.a * lueur;
                m.emission = interieur * _MontSaison.w * allume * (verre ? lerp(half3(3.0, 1.15, 0.28), half3(3.0, 1.55, 0.6), variation) : m.couleur * half3(1.7, 1.05, 0.6));
                if (verre) m.rugosite = relief.z;
                #if defined(_CHANTIER)
                [branch] if (_Feu.y > 0.001)
                {
                    // La suie prend le bois jusqu'au cœur et la pierre par nappes ; la braise reste dans les fentes du bois, et au bord de ce
                    // qui brûle ; par les ouvertures on voit les flammes du dedans. Avec l'âge, la pluie lave la pierre et argente le bois, puis
                    // l'herbe et la mousse prennent ce qui regarde le ciel, vertes ou jaunes comme la saison.
                    bool pierre = _BatiGroupes[c] < 0.5; half4 nappe = Bruit(plan, 3.7), fente = Bruit(plan.yx, 0.61); half age = saturate(-_Feu.w), vit = 0.72 + 0.28 * sin(_MontVent.w * 1.9 + nappe.g * 23);
                    half noir = saturate(_Feu.y * (pierre ? 0.42 + 0.95 * nappe.r + 0.5 * (grain.g - 0.5) : 1.3)), gris = dot(m.couleur, half3(0.3, 0.5, 0.2));
                    half3 suie = pierre ? gris * half3(0.17, 0.158, 0.15) : lerp(gris * half3(0.17, 0.158, 0.15), half3(0.105, 0.1, 0.092) * (0.6 + 0.8 * image.a), age * saturate(0.35 + 1.1 * fente.g));
                    m.couleur = lerp(m.couleur, suie * (0.55 + 0.9 * grain.r), noir); m.rugosite = lerp(m.rugosite, 0.93, noir);
                    half pousse = age * smoothstep(0.42, 0.62, nGrand.y * 0.8 + (nappe.g - 0.5) * 0.8 + (grain.b - 0.5) * 0.5 + 0.3 * age - (pierre ? 0.3 : 0.62)) * saturate(1.25 - hauteur * 0.16);
                    m.couleur = lerp(m.couleur, lerp(half3(0.17, 0.135, 0.06), half3(0.085, 0.125, 0.03), saturate(_MontSaison.z * 1.4 + nappe.r - 0.5)) * (0.55 + 0.9 * fente.r), pousse); m.rugosite = lerp(m.rugosite, 0.95, pousse);
                    m.emission = m.emission * (1 - noir) + dedans * max(0, _Feu.w) * vit * (0.35 + 1.3 * fente.r) * half3(6.0, 1.9, 0.32);
                    if (!pierre) m.emission += _Feu.z * vit * smoothstep(0.56, 0.74, fente.b) * half3(3.6, 0.72, 0.07);
                    m.emission += _Feu.z * vit * saturate(1 - Reste(i.monde, i.etat.x) / 0.34) * saturate(_Feu.x) * half3(4.4, 1.15, 0.12);
                    neige *= saturate(1 - 1.6 * _Feu.z);
                }
                #endif
                // Une vue du plan peint la maison entière de la teinte de son mot : son relief et ses bois la dessinent encore, aucune neige ne la cache.
                [branch] if (_Vue.w > 0.5) { bool bois = _BatiGroupes[c] > 0.5 && _BatiGroupes[c] < 1.5; m.couleur = _Vue.rgb * (0.48 + 0.22 * image.a) * (bois ? 0.7 : 1) * lerp(0.9, 1.08, nuage.r); m.rugosite = 0.9; neige = 0; m.peinte = 1; }
                Enneiger(m, i.monde, nGrand, neige, exposition, relief.w * lerp(0.86, 1, variation));
                half ouverture = Ouverture(i.monde, nGrand) * (1 - 0.75 * interieur * !verre);
                return half4(Eclairer(m, i.monde, i.clip, ouverture), 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ZWrite On ZTest LEqual ColorMask 0 Cull Off
            HLSLPROGRAM
            #pragma multi_compile_local _ _CHANTIER _ROULE
            #pragma vertex SommetOmbre
            #pragma fragment Rien
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            #pragma multi_compile_instancing
            float3 _LightDirection;
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"
            Passage SommetOmbre(Entree e)
            {
                Passage o = (Passage)0;
                UNITY_SETUP_INSTANCE_ID(e);
                UNITY_TRANSFER_INSTANCE_ID(e, o);
                half3 n; float3 p = Placer(e, n);
                // L'ombre d'un chaume vient de sa forme moyenne, plus lisse que celle qu'on voit de près : portée dessous, elle ne tache pas ses creux.
                o.monde = p; o.etat = e.etat;
                if (abs(e.etat.x * 255 - _RangDuChaume) < 0.5) p -= n * 0.12;
                o.clip = ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(p, n, _LightDirection)));
                return o;
            }
            half4 Rien(Passage i) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i);
                FondreLeNiveau(i.clip); Decouvrir(i.monde, i.etat.x); Paraitre(i.clip);
                return 0;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On ColorMask R Cull [_Faces]
            HLSLPROGRAM
            #pragma multi_compile_local _ _CHANTIER _ROULE
            #pragma vertex SommetProfond
            #pragma fragment Profondeur
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            #pragma multi_compile_instancing
            Passage SommetProfond(Entree e)
            {
                Passage o = (Passage)0;
                UNITY_SETUP_INSTANCE_ID(e);
                UNITY_TRANSFER_INSTANCE_ID(e, o);
                half3 n; o.monde = Placer(e, n); o.etat = e.etat; o.clip = TransformWorldToHClip(o.monde);
                return o;
            }
            half Profondeur(Passage i) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i);
                FondreLeNiveau(i.clip); Decouvrir(i.monde, i.etat.x); Paraitre(i.clip);
                return i.clip.z;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            ZWrite On Cull [_Faces]
            HLSLPROGRAM
            #pragma multi_compile_local _ _CHANTIER _ROULE
            #pragma vertex SommetNormal
            #pragma fragment Normale
            #pragma multi_compile_fragment _ LOD_FADE_CROSSFADE
            #pragma multi_compile_instancing
            Passage SommetNormal(Entree e)
            {
                Passage o = (Passage)0;
                UNITY_SETUP_INSTANCE_ID(e);
                UNITY_TRANSFER_INSTANCE_ID(e, o);
                o.monde = Placer(e, o.normale); o.etat = e.etat; o.clip = TransformWorldToHClip(o.monde);
                return o;
            }
            half4 Normale(Passage i, bool devant : SV_IsFrontFace) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i);
                FondreLeNiveau(i.clip); Decouvrir(i.monde, i.etat.x); Paraitre(i.clip);
                return half4(devant ? normalize(i.normale) : _Montee.w > 0.5 ? half3(0, 1, 0) : -normalize(i.normale), 0);
            }
            ENDHLSL
        }
    }
}
