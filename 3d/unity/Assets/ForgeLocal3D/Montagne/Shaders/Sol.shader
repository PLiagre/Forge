// Le sol : terre, boue, herbe, feuilles, pavés, roche et neige, mêlés selon le passage, la pente, l'abri et la saison.
Shader "Forge/Montagne/Sol"
{
    Properties
    {
        [NoScaleOffset] _Couleur("Couleurs, hauteur en alpha", 2DArray) = "" {}
        [NoScaleOffset] _Relief("Normales, rugosité, occlusion", 2DArray) = "" {}
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry-20" }

        HLSLINCLUDE
        #pragma target 4.5
        #include "SolDeMontagne.hlsl"
        TEXTURE2D_ARRAY(_Couleur); SAMPLER(sampler_Couleur);
        TEXTURE2D_ARRAY(_Relief); SAMPLER(sampler_Relief);
        // L'ordre du tableau `Sol` de matieres.json.
        #define NEIGE 0
        #define TERRE 1
        #define BOUE 2
        #define PRE 3
        #define HERBE_SECHE 4
        #define FEUILLES 5
        #define PAVES 6
        #include "Roche.hlsl"
        #define GRAVIER 9
        #define LABOUR 10
        #define SOUS_BOIS 11

        struct Entree { float3 position : POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
        struct Passage { float4 clip : SV_POSITION; float3 monde : TEXCOORD0; float maille : TEXCOORD1; };

        // Un sommet d'un anneau, en mètres du monde. Près du bord de l'anneau, un sommet sur deux glisse sur son voisin : le
        // bord épouse alors la maille, deux fois plus large, de l'anneau suivant.
        float3 PointDeLAnneau(float3 local, out float maille)
        {
            float3 p = TransformObjectToWorld(local);
            maille = length(float3(UNITY_MATRIX_M._m00, UNITY_MATRIX_M._m10, UNITY_MATRIX_M._m20));
            float bord = max(abs(local.x), abs(local.z)) / 80.0; // COTE / 2
            float2 impair = frac(p.xz / (2 * maille) + 0.001) * 2 * maille;
            float glisse = saturate((bord - 0.72) / 0.22);
            p.xz -= impair * glisse;
            maille *= 1 + glisse;
            return p;
        }

        half Pres(float loin) { return saturate(2 - loin / _SolGrille.y * 2); }

        // La normale du sol soulevé, à la finesse donnée.
        half3 NormaleDuSol(float2 p, float y, float e, float loin, Pas s, out half3 grande)
        {
            float g = _SolCadre.w / _SolGrille.x;
            float2 pente = float2(HauteurLisse(p + float2(g, 0)) - HauteurLisse(p - float2(g, 0)), HauteurLisse(p + float2(0, g)) - HauteurLisse(p - float2(0, g))) / (2 * g);
            float2 fin = float2(Fouler(p + float2(e, 0), y, e).leve - s.leve, Fouler(p + float2(0, e), y, e).leve - s.leve) / e * Pres(loin);
            grande = normalize(half3(-pente.x, 1, -pente.y));
            return normalize(half3(-pente.x - fin.x, 1, -pente.y - fin.y));
        }

        Passage Soulever(Entree e)
        {
            Passage o;
            UNITY_SETUP_INSTANCE_ID(e);
            float3 p = PointDeLAnneau(e.position, o.maille);
            p.y = HauteurDuSol(p.xz);
            p.y += Fouler(p.xz, p.y, o.maille).leve * Pres(distance(p.xz, _WorldSpaceCameraPos.xz));
            // Au-delà du site, le sol tombe : le lointain prend sa place au même bord, et rien ne dépasse.
            float2 dehors = max(_SolCadre.xy - p.xz, p.xz - _SolCadre.xy - _SolCadre.w);
            p.y -= 40 * saturate(max(dehors.x, dehors.y) / max(o.maille, 0.01));
            o.monde = p;
            o.clip = TransformWorldToHClip(p);
            return o;
        }
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Soulever
            #pragma fragment Pixel
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #pragma multi_compile_fragment _ _SCREEN_SPACE_OCCLUSION
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile _ _FORWARD_PLUS

            struct Couche { half4 couleur, relief; };
            Couche Lire(uint c, float2 p, float2 dx, float2 dy)
            {
                Couche r;
                float k = _SolCouches[c].x;
                r.couleur = SAMPLE_TEXTURE2D_ARRAY_GRAD(_Couleur, sampler_Couleur, p * k, c, dx * k, dy * k);
                r.relief = SAMPLE_TEXTURE2D_ARRAY_GRAD(_Relief, sampler_Relief, p * k, c, dx * k, dy * k);
                r.couleur.rgb *= _SolCouches[c].y > 2.01 ? _SolCouches[c].y : 1; // une couche neutre sort de moyenne 1
                return r;
            }
            // Mêle deux matières par leur hauteur : la plus haute l'emporte, le passage de l'une à l'autre suit leur grain.
            void Meler(inout Couche a, Couche b, half t)
            {
                half h = saturate((t - 0.5) * 2 + 0.5 + (b.couleur.a - a.couleur.a) * 0.45 * (1 - abs(t - 0.5) * 2));
                h = saturate((h - 0.5) * 2.2 + 0.5);
                h = lerp(t, h, 0.8);
                a.couleur = lerp(a.couleur, b.couleur, h);
                a.relief = lerp(a.relief, b.relief, h);
            }

            half4 Pixel(Passage i) : SV_Target
            {
                float2 p = i.monde.xz, dx = ddx(p), dy = ddy(p);
                float loin = distance(i.monde, _WorldSpaceCameraPos);
                float y0 = HauteurLisse(p), e = max(0.028, loin * 0.0024);
                Pas s = Fouler(p, y0, e);
                half3 nGrand, nSol = NormaleDuSol(p, y0, e, loin, s, nGrand);

                half4 large = Bruit(p, 17), moyen = Bruit(p, 4.3);
                half humide = _MontSaison.x;
                // Un blé debout cache le chaume et la terre d'où il sort.
                half debout = Debout(s.cultive, s.laniere, p), couvert = saturate((debout - 0.04) * 3.4); s.chaume *= 1 - couvert; s.labour *= 1 - couvert * 0.85; s.semis *= 1 - couvert;
                // L'herbe du sol naturel, rase et sèche au bord des chemins ; un second tirage plus large casse sa répétition.
                Couche c = Lire(PRE, p, dx, dy), autre = Lire(PRE, p.yx * 0.31 + 0.37, dx.yx * 0.31, dy.yx * 0.31);
                // Un pré n'est jamais d'un seul vert : des creux humides, des buttes sèches, des refus que les bêtes laissent.
                half4 vaste = lerp(Bruit(p, 61), Bruit(float2(dot(p, float2(0.77, 0.64)), dot(p, float2(-0.64, 0.77))), 97), 0.5), menu = Bruit(p.yx, 1.37);
                half sec = smoothstep(0.42, 0.72, vaste.g * 0.45 + large.b * 0.3 + moyen.b * 0.25);
                c.couleur.rgb = lerp(c.couleur.rgb, autre.couleur.rgb, 0.4) * TeinteDeLHerbe(saturate(VerdeurIci(large, moyen) - 0.55 * sec), 0.62) * lerp(0.62, 1.34, saturate(menu.b * 0.5 + menu.g * 0.25 + moyen.g * 0.4 - 0.08)) * lerp(1.08, 0.74, smoothstep(0.5, 0.75, vaste.r * 0.6 + large.r * 0.4));
                c.relief.z = 1; // l'herbe ne brille pas, même à contre-jour
                half rase = smoothstep(0.02, 0.2, s.passage + (moyen.g - 0.5) * 0.12);
                [branch] if (rase > 0.01) { Couche seche = Lire(HERBE_SECHE, p, dx, dy); seche.couleur.rgb *= half3(0.52, 0.53, 0.43); Meler(c, seche, rase * 0.8); }
                Couche terre = Lire(TERRE, p, dx, dy);
                half battu = max(s.passage, s.foule);
                [branch] if (battu * humide > 0.02) Meler(terre, Lire(BOUE, p.yx, dy.yx, dx.yx), saturate(battu * 1.2 * humide + (moyen.g - 0.5) * 0.7 + s.orniere * 0.3));
                // Des cailloux affleurent par plaques là où les roues passent.
                half caillou = smoothstep(0.52, 0.7, large.g * 0.6 + moyen.r * 0.4) * s.passage;
                [branch] if (caillou > 0.02) Meler(terre, Lire(GRAVIER, p, dx, dy), caillou * 0.85);
                Meler(c, terre, saturate(smoothstep(0.08, 0.42, s.passage) + s.labour + (1 - s.exposition) * 0.75 + (moyen.r - 0.72) * 0.9));
                // Là où une armée a passé, l'herbe se couche et se salit ; la terre paraît par empreintes, puis partout.
                [branch] if (s.foule > 0.01)
                {
                    half pied = Bruit(p, 0.61).g * 0.55 + menu.r * 0.45;
                    c.couleur.rgb *= lerp(1, half3(0.84, 0.77, 0.64), saturate(s.foule * 2.4));
                    Couche foulee = terre; foulee.couleur.rgb *= half3(1.10, 0.95, 0.76);
                    Meler(c, foulee, smoothstep(0.32, 0.88, s.foule * 1.1 + (pied - 0.5) * 0.95 + (moyen.g - 0.5) * 0.25) * 0.94);
                }
                [branch] if (s.labour > 0.01) { Couche sillons = Lire(LABOUR, p, dx, dy); sillons.couleur.rgb = lerp(sillons.couleur.rgb, dot(sillons.couleur.rgb, 0.333) * half3(1.12, 0.98, 0.84), 0.6) * lerp(0.62, 1.05, s.rang) * lerp(0.85, 1.12, large.r); Meler(c, sillons, saturate(s.labour * 1.15)); }
                // Le chaume : des rangs de paille coupée. Le semis : des pousses courtes, vertes en automne comme sous la neige mince.
                [branch] if (s.chaume > 0.01)
                {
                    Couche paille = Lire(HERBE_SECHE, p, dx, dy); paille.couleur.rgb *= lerp(half3(0.62, 0.5, 0.3), half3(1.3, 1.08, 0.66), s.rang) * lerp(0.85, 1.12, large.g);
                    paille.couleur.rgb = VieillirLaPaille(paille.couleur.rgb);
                    Meler(c, paille, saturate(s.chaume * 1.1));
                }
                [branch] if (s.semis > 0.01) c.couleur.rgb = lerp(c.couleur.rgb, half3(0.075, 0.115, 0.028) * lerp(0.8, 1.35, moyen.r), s.semis * smoothstep(0.35, 0.8, s.rang + (moyen.g - 0.5) * 0.5) * 0.8);
                [branch] if (couvert > 0.004)
                {
                    // De loin on voit les épis ; à ses pieds, l'ombre d'entre les tiges.
                    half3 bles = TeinteDesBles(s.laniere, saturate(moyen.r * 0.4 + menu.g * 0.5 + s.rang * 0.25 - 0.12)) * lerp(0.34, 1, smoothstep(4, 26, loin));
                    c.couleur.rgb = lerp(c.couleur.rgb, bles, couvert * 0.96); c.relief = lerp(c.relief, half4(0.5, 0.5, 1, 0.9), couvert);
                }
                // Les prés de mai : pissenlits et marguerites, par taches ; de loin, à peine une ombre de jaune.
                [branch] if (_MontTerres.x > 0.01)
                {
                    half pre = saturate(1 - s.passage * 4 - s.labour * 3 - s.chaume - s.semis - s.cultive - s.sousBois - s.pave) * _MontTerres.x * smoothstep(0.42, 0.62, vaste.b * 0.5 + large.g * 0.5);
                    half semee = smoothstep(0.80, 0.88, Bruit(p, 0.83).a) * saturate(1.7 - loin / 26);
                    c.couleur.rgb = lerp(lerp(c.couleur.rgb, moyen.b > 0.52 ? half3(0.62, 0.45, 0.03) : half3(0.62, 0.62, 0.56), semee * pre), half3(0.34, 0.30, 0.03), 0.10 * saturate(loin / 30 - 0.3) * pre);
                }
                // Au loin les arbres ne portent plus d'ombre : le sol d'un bois la garde.
                [branch] if (s.sousBois > 0.02) { Couche bois = Lire(SOUS_BOIS, p, dx, dy); bois.couleur.rgb *= lerp(1, 0.34, smoothstep(50, 170, loin)); Meler(c, bois, s.sousBois * 0.9); }
                half feuilles = _MontSaison.y * saturate((large.r - 0.5) * 2.6 + (moyen.g - 0.5) * 1.6 + s.sousBois * 0.5) * (1 - s.passage * 0.75) * (1 - saturate(s.labour + s.chaume + s.semis));
                [branch] if (feuilles > 0.02) Meler(c, Lire(FEUILLES, p, dx, dy), feuilles);
                [branch] if (s.pave > 0.01)
                {
                    Couche paves = Lire(PAVES, p, dx, dy);
                    // La boue et la terre remplissent les joints.
                    paves.couleur.rgb = lerp(paves.couleur.rgb, terre.couleur.rgb, saturate(0.75 - paves.couleur.a * 1.5) * (0.4 + 0.5 * humide));
                    Meler(c, paves, s.pave);
                }
                half paroi = 0; half3 nRoche = nSol;
                half roche = smoothstep(0.80, 0.66, nGrand.y + (moyen.g - 0.5) * 0.12);
                [branch] if (roche > 0.01)
                {
                    Paroi b = LireLaRoche(i.monde, nGrand, 0); Couche r;
                    r.couleur = half4(b.couleur, b.hauteur); r.relief = half4(0.5, 0.5, saturate((b.rugosite - 0.45) / 0.55), b.creux);
                    Meler(c, r, roche); paroi = roche; nRoche = b.normale;
                }

                Matiere m = (Matiere)0;
                m.couleur = c.couleur.rgb * lerp(0.95, 1.4, large.r * 0.6 + moyen.r * 0.4) * lerp(0.72, 1.22, c.couleur.a);
                half2 xy = (c.relief.xy * 2 - 1) * 1.15;
                m.normale = normalize(lerp(half3(nSol.x + xy.x, nSol.y, nSol.z + xy.y), nRoche, paroi));
                m.rugosite = 0.45 + 0.55 * c.relief.z;
                m.occlusion = c.relief.w;
                // L'eau reste dans les ornières et les creux.
                half flaque = humide * saturate(s.orniere * 1.4 + battu * 0.7 * smoothstep(0.56, 0.7, moyen.g) - c.couleur.a * 0.8) * (1 - s.pave * 0.6) * s.exposition;
                m.couleur *= 1 - 0.5 * flaque - 0.2 * humide * s.exposition;
                m.rugosite = lerp(lerp(m.rugosite, m.rugosite * 0.8, humide), 0.07, smoothstep(0.45, 0.75, flaque));
                m.normale = normalize(lerp(m.normale, half3(0, 1, 0), smoothstep(0.35, 0.75, flaque) * 0.92));

                // La neige : elle couvre d'autant plus qu'elle est épaisse ; mince, elle laisse passer mottes et cailloux.
                half retenue = smoothstep(0.52, 0.86, nGrand.y + (large.g - 0.5) * 0.18 + roche * ((c.couleur.a - 0.5) * 0.5 + m.normale.y - nGrand.y));
                half couvre = s.neige * retenue * (1 - 0.62 * s.rang * saturate(s.labour + s.chaume + s.semis));
                // De loin, une neige trouée se lit comme un gris moyen : ses bords ne tremblent pas.
                half brin = Bruit(p, 0.71).g * 0.6 + c.couleur.a * 0.4;
                couvre = smoothstep(0.10, 0.42 + 0.25 * saturate(loin / 220 - 0.3), couvre * 1.35 - brin * 0.42 * (1 - couvre) * (1 - roche) + (moyen.b - 0.5) * 0.16 * (1 - roche));
                [branch] if (couvre > 0.003)
                {
                    Couche n = Lire(NEIGE, p, dx, dy);
                    // Sous les pas, elle prend la terre : grise, puis brune là où elle s'amincit.
                    half salete = s.tasse * saturate(0.45 + 0.75 * (moyen.g - 0.3) + 0.5 * s.orniere) + smoothstep(0.05, 0.25, s.passage) * 0.12;
                    // De loin, le carreau de neige se répéterait : son grain s'efface, de longues ondes de vent le remplacent.
                    half grain = saturate(1.5 - loin / 40);
                    half4 vent = Bruit(float2(dot(p, float2(0.83, 0.55)), dot(p, float2(-0.55, 0.83)) * 3), 47);
                    n.couleur.a = lerp(0.35 + 0.5 * vent.r, n.couleur.a, grain * 0.75);
                    half3 blanc = lerp(half3(0.62, 0.66, 0.73), half3(0.76, 0.785, 0.825), n.couleur.a) * lerp(0.93, 1.03, large.g);
                    blanc = lerp(blanc, c.couleur.rgb * 1.5 + half3(0.25, 0.235, 0.215), saturate(salete) * 0.8);
                    half2 nn = (n.relief.xy * 2 - 1) * lerp(1.0, 0.7, s.tasse) * grain + (vent.gb - 0.5) * 0.16 * (1 - grain * 0.6);
                    m.couleur = lerp(m.couleur, blanc, couvre);
                    m.normale = normalize(lerp(m.normale, half3(nSol.x + nn.x, nSol.y, nSol.z + nn.y), couvre));
                    m.rugosite = lerp(m.rugosite, lerp(0.74, 0.62, s.tasse), couvre);
                    m.occlusion = lerp(m.occlusion, 1, couvre * 0.8);
                }
                m.couleur = lerp(m.couleur, half3(0.10, 0.013, 0.009), s.sang); m.rugosite = lerp(m.rugosite, 0.4, s.sang * 0.6);
                half ouverture = Ouverture(float3(p.x, y0, p.y), half3(0, 1, 0));
                half3 lueur = Eclairer(m, i.monde, i.clip, ouverture);
                [branch] if (_SolConstruire > 0.001)
                {
                    // Libre, le sol s'éclaire d'un vert pâle quadrillé ; trop raide, il se hachure de rouge ; pris, il s'assombrit un peu.
                    half4 plan = SAMPLE_TEXTURE2D_LOD(_SolABatir, sampler_LinearClamp, CoordonneeDuSol(p), 0); half clarte = dot(lueur, half3(0.3, 0.6, 0.1)) + 0.12;
                    float2 g = abs(frac(p / 10) - 0.5) * 10, w = max(fwidth(p) * 0.8, 0.05); half trame = max(smoothstep(5 - w.x - 0.05, 5, g.x), smoothstep(5 - w.y - 0.05, 5, g.y)) * saturate(2 - loin / 260);
                    float rayures = frac((p.x + p.y + i.monde.y) / 3.2); half hachure = smoothstep(0.42, 0.5, abs(rayures - 0.5) * 2) * saturate(2.2 - loin / 420) + 0.5 * saturate(loin / 420 - 1.2);
                    half3 teinte = lerp(lueur, clarte * half3(0.62, 1.15, 0.5), smoothstep(0.35, 0.65, plan.r) * (0.24 + 0.3 * trame));
                    teinte = lerp(teinte, clarte * half3(1.5, 0.3, 0.2), smoothstep(0.35, 0.65, plan.g) * (0.22 + 0.4 * hachure));
                    lueur = lerp(lueur, teinte * lerp(1, 0.82, plan.b), _SolConstruire);
                }
                return half4(lueur, 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ZWrite On ZTest LEqual ColorMask 0
            HLSLPROGRAM
            #pragma vertex SommetOmbre
            #pragma fragment Rien
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"
            float3 _LightDirection;
            float4 SommetOmbre(Entree e) : SV_POSITION
            {
                float maille; float3 p = PointDeLAnneau(e.position, maille);
                p.y = HauteurDuSol(p.xz) - 0.05;
                return ApplyShadowClamping(TransformWorldToHClip(ApplyShadowBias(p, float3(0, 1, 0), _LightDirection)));
            }
            half4 Rien() : SV_Target { return 0; }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On ColorMask R
            HLSLPROGRAM
            #pragma vertex Soulever
            #pragma fragment Profondeur
            half Profondeur(Passage i) : SV_Target { return i.clip.z; }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            ZWrite On
            HLSLPROGRAM
            #pragma vertex Soulever
            #pragma fragment Normale
            half4 Normale(Passage i) : SV_Target
            {
                float2 p = i.monde.xz; float y0 = HauteurDuSol(p), e = max(i.maille, 0.05); half3 grande;
                return half4(NormaleDuSol(p, y0, e, distance(i.monde, _WorldSpaceCameraPos), Fouler(p, y0, e), grande), 0);
            }
            ENDHLSL
        }
    }
}
