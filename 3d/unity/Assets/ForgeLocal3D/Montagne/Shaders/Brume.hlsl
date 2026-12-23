// La brume de la vallée : ce qu'elle laisse passer entre l'œil et un point, et la lumière qu'elle ajoute. La passe d'image
// (`Brume.shader`) s'en sert pour tout ce qui est opaque ; ce qui se dessine après elle, l'eau, s'embrume lui-même.
#ifndef FORGE_BRUME_INCLUS
#define FORGE_BRUME_INCLUS
float4 _BrumeCouleur;   // la lumière du ciel dans la brume
float4 _BrumeSoleil;    // celle du soleil ; l'étroitesse du halo dans l'alpha
float4 _BrumeForme;     // densité par mètre au sol ; hauteur de chute ; altitude du sol ; densité de fond
float4 _BrumeDirection; // vers le soleil ; opacité maximale
float4 _BrumeNappe;     // la brume du matin : densité par mètre au plus bas ; hauteur de chute ; son altitude ; libre

// Ce qu'on traverse d'une nappe mince couchée au fond de la vallée, entre deux altitudes. Elle est plus épaisse par endroits.
float TraverserLaNappe(float3 o, float3 v, float d)
{
    if (_BrumeNappe.x < 1e-5) return 0;
    float2 q = o.xz + v.xz * min(d, 2500) * 0.8; float tache = 0.75 + 0.45 * sin(q.x * 0.013 + 1.7 * sin(q.y * 0.0085)) * sin(q.y * 0.0117 + 1.3 * sin(q.x * 0.0071));
    float h = _BrumeNappe.y, y1 = o.y + v.y * d, e0 = exp(-max((o.y - _BrumeNappe.z) / h, -1.2)), e1 = exp(-max((y1 - _BrumeNappe.z) / h, -1.2));
    return _BrumeNappe.x * tache * (abs(y1 - o.y) > 0.05 ? h * abs(e1 - e0) / max(abs(v.y), 1e-4) : e0 * d);
}

// La lumière de la brume dans les trois premiers canaux, déjà pesée ; ce qui passe à travers dans le dernier.
half4 Embrumer(float3 o, float3 v, bool ciel)
{
    float d = ciel ? 42000 : length(v);
    v = normalize(v);
    // L'intégrale d'une densité qui décroît en exponentielle avec l'altitude.
    float h = _BrumeForme.y, a = exp(-max(-60, o.y - _BrumeForme.z) / h), b = v.y * d / h;
    float epais = _BrumeForme.x * a * (abs(b) > 0.001 ? d * (1 - exp(-max(b, -40))) / b : d) + _BrumeForme.w * d * (ciel ? exp(-saturate(v.y) * 14) : 1);
    epais += min(TraverserLaNappe(o, v, ciel ? 9000 : d), 2.6);
    float passe = max(exp(-epais), 1 - _BrumeDirection.w);
    half face = saturate(dot(v, _BrumeDirection.xyz) * 0.5 + 0.5);
    half3 c = _BrumeCouleur.rgb + _BrumeSoleil.rgb * pow(face, _BrumeSoleil.a);
    return half4(c * (1 - passe), passe);
}
#endif
