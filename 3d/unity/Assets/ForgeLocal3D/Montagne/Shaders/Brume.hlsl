// La brume de la vallée : ce qu'elle laisse passer entre l'œil et un point, et la lumière qu'elle ajoute. La passe d'image
// (`Brume.shader`) s'en sert pour tout ce qui est opaque ; ce qui se dessine après elle, l'eau, s'embrume lui-même.
#ifndef FORGE_BRUME_INCLUS
#define FORGE_BRUME_INCLUS
float4 _BrumeCouleur;   // la lumière du ciel dans la brume
float4 _BrumeSoleil;    // celle du soleil ; l'étroitesse du halo dans l'alpha
float4 _BrumeForme;     // densité par mètre au sol ; hauteur de chute ; altitude du sol ; densité de fond
float4 _BrumeDirection; // vers le soleil ; opacité maximale

// La lumière de la brume dans les trois premiers canaux, déjà pesée ; ce qui passe à travers dans le dernier.
half4 Embrumer(float3 o, float3 v, bool ciel)
{
    float d = ciel ? 42000 : length(v);
    v = normalize(v);
    // L'intégrale d'une densité qui décroît en exponentielle avec l'altitude.
    float h = _BrumeForme.y, a = exp(-max(-60, o.y - _BrumeForme.z) / h), b = v.y * d / h;
    float epais = _BrumeForme.x * a * (abs(b) > 0.001 ? d * (1 - exp(-max(b, -40))) / b : d) + _BrumeForme.w * d * (ciel ? exp(-saturate(v.y) * 14) : 1);
    float passe = max(exp(-epais), 1 - _BrumeDirection.w);
    half face = saturate(dot(v, _BrumeDirection.xyz) * 0.5 + 0.5);
    half3 c = _BrumeCouleur.rgb + _BrumeSoleil.rgb * pow(face, _BrumeSoleil.a);
    return half4(c * (1 - passe), passe);
}
#endif
