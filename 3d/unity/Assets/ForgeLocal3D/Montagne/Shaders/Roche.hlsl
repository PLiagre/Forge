// La roche des falaises : un calcaire gris en bancs, lu de trois côtés à la fois pour que rien ne s'étire. Le sol raide et les
// rochers posés dessus prennent la même ; on ne voit pas où l'un finit. À inclure après `_Couleur` et `_Relief`, les images du sol.
#ifndef FORGE_ROCHE_INCLUS
#define FORGE_ROCHE_INCLUS
#define FALAISE 7
#define ROCHE 8

struct Paroi { half3 couleur, normale; half rugosite, creux, hauteur; };

// `ecart` décale l'image : deux rochers voisins ne montrent pas le même morceau.
Paroi LireLaRoche(float3 p, half3 n, float3 ecart)
{
    Paroi r;
    half3 poids = pow(abs(n), 5); poids /= dot(poids, 1);
    float3 q = p + ecart; half4 c = 0, d = 0; half3 relief = 0; half2 fin = 0;
    float kf = _SolCouches[FALAISE].x, kr = _SolCouches[ROCHE].x;
    // Un plan de lecture par axe ; un axe qui pèse peu ne se lit pas.
    [unroll] for (int axe = 0; axe < 3; axe++)
    {
        [branch] if (poids[axe] > 0.02)
        {
            float2 uv = axe == 0 ? q.zy : axe == 1 ? q.xz : q.xy;
            half4 a = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, uv * kf, FALAISE), ra = SAMPLE_TEXTURE2D_ARRAY(_Relief, sampler_Relief, uv * kf, FALAISE);
            // Le même calcaire, couché et plus large, par taches : l'image ne se compte plus le long de la paroi.
            half autre = smoothstep(0.42, 0.58, Bruit(uv + 7.1, 31).r);
            a = lerp(a, SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, float2(uv.y, -uv.x) * kf * 0.61 + 0.37, FALAISE), autre);
            half4 b = SAMPLE_TEXTURE2D_ARRAY(_Couleur, sampler_Couleur, uv * kr, ROCHE), rb = SAMPLE_TEXTURE2D_ARRAY(_Relief, sampler_Relief, uv * kr, ROCHE);
            c += a * poids[axe]; d += b * poids[axe];
            half2 t = (ra.xy * 2 - 1) * 1.5 + (rb.xy * 2 - 1) * 1.1;
            relief += poids[axe] * (axe == 0 ? half3(0, t.y, t.x) : axe == 1 ? half3(t.x, 0, t.y) : half3(t.x, t.y, 0));
            fin += half2(rb.z, ra.w * rb.w) * poids[axe];
        }
    }
    // De grandes taches, des coulures sombres sous les surplombs : une paroi de cent mètres n'est jamais d'un seul ton.
    half4 large = Bruit(p.xz + p.y * 0.6, 29), moyen = Bruit(p.zx - p.y * 0.35, 7.3), coulure = Bruit(float2(dot(p.xz, float2(0.7, 0.72)) * 1.6, p.y * 0.11), 9);
    half gris = dot(c.rgb, half3(0.3, 0.55, 0.15));
    d.rgb *= _SolCouches[ROCHE].y > 2.01 ? _SolCouches[ROCHE].y : 1; // une couche neutre sort de moyenne 1
    half3 couleur = lerp(c.rgb, gris * half3(1.03, 1.0, 0.94), 0.62) * lerp(1, d.rgb, 0.8) * 1.25;
    couleur *= lerp(0.72, 1.3, saturate(large.r * 0.65 + moyen.g * 0.35)) * lerp(1, 0.55, smoothstep(0.58, 0.8, coulure.g) * (1 - saturate(n.y * 2)));
    couleur = lerp(couleur, couleur * half3(1.18, 1.0, 0.78), smoothstep(0.55, 0.8, large.b) * 0.55);
    // La mousse et le lichen tiennent sur ce qui regarde le ciel.
    half mousse = smoothstep(0.35, 0.75, n.y + (moyen.b - 0.5) * 0.7 + (d.a - 0.5) * 0.4) * saturate(_MontSaison.z * 1.3 + 0.1);
    r.couleur = lerp(couleur, half3(0.085, 0.095, 0.035) * (0.7 + 0.8 * moyen.r), mousse * 0.55);
    // Le dessous d'un surplomb ne voit que la paroi, et l'eau y a noirci la pierre.
    r.couleur = lerp(r.couleur, dot(r.couleur, half3(0.3, 0.55, 0.15)) * half3(0.68, 0.7, 0.73), saturate(-1.4 * n.y - 0.1));
    r.normale = normalize(n + relief);
    r.rugosite = 0.55 + 0.42 * fin.x;
    r.creux = fin.y; r.hauteur = d.a;
    return r;
}
#endif
