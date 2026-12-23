using UnityEngine;

namespace Forge.Montagne
{
    // L'état du décor à un jour de l'année : ce que la neige couvre, la lumière, la brume, le ciel. Une suite de nombres
    // qui se mêlent : passer d'un jour au suivant ne change jamais rien d'un coup.
    public struct Saison
    {
        public float couverture, epaisseur, fonte, givre;       // la neige : part couverte, mètres au sol, fonte, givre des arbres
        public float humidite, feuilles, verdeur, fenetres;     // le sol mouillé, les feuilles tombées, l'herbe verte, la lumière des fenêtres
        public float feux;                                      // la part des cheminées qui fument
        public float feuillage, verdure, branches;              // les arbres : feuilles encore tenues, leur vert, neige sur les branches
        public float ciel;                                      // 0, le ciel d'hiver ; 1, celui d'automne
        public float clarteDuCiel;                              // ce que vaut sa lumière moyenne
        public Color soleil; public float force, elevation, azimut; // le soleil : couleur, éclairement, hauteur, direction d'où il vient
        public Color sol;                                       // la lumière que le sol renvoie, comme une couleur
        public Color brume; public float densite, chute, fond, opacite; // la brume : couleur, densité par mètre au sol, hauteur de chute
        public Color halo; public float etroitesse;             // sa clarté vers le soleil
        public float exposition, contraste, saturation, chaleur; // la pellicule
        public float vent;

        public static readonly Saison Hiver = new Saison
        {
            couverture = 0.82f, epaisseur = 0.13f, fonte = 0.35f, givre = 0.34f, humidite = 0.45f, feuilles = 0.1f, verdeur = 0.12f, fenetres = 0.5f, feux = 0.86f,
            feuillage = 0.05f, verdure = 0, branches = 0.5f,
            ciel = 0, clarteDuCiel = 0.66f, soleil = new Color(1.0f, 0.87f, 0.72f), force = 2.7f, elevation = 21, azimut = 205,
            sol = new Color(0.62f, 0.64f, 0.68f), brume = new Color(0.50f, 0.555f, 0.63f), densite = 0.0006f, chute = 130, fond = 0.00005f, opacite = 0.93f,
            halo = new Color(0.42f, 0.35f, 0.28f), etroitesse = 9, exposition = -0.2f, contraste = 24, saturation = -6, chaleur = -6, vent = 0.5f,
        };

        public static readonly Saison Automne = new Saison
        {
            couverture = 0, epaisseur = 0, fonte = 0, givre = 0, humidite = 0.42f, feuilles = 0.45f, verdeur = 0.6f, fenetres = 0.12f, feux = 0.45f,
            feuillage = 0.88f, verdure = 0.18f, branches = 0,
            ciel = 1, clarteDuCiel = 0.85f, soleil = new Color(1.0f, 0.80f, 0.58f), force = 3.3f, elevation = 26, azimut = 212,
            sol = new Color(0.20f, 0.17f, 0.12f), brume = new Color(0.52f, 0.58f, 0.66f), densite = 0.00055f, chute = 85, fond = 0.00004f, opacite = 0.93f,
            halo = new Color(0.8f, 0.62f, 0.4f), etroitesse = 12, exposition = -0.02f, contraste = 18, saturation = -4, chaleur = 6, vent = 0.6f,
        };

        public static Saison Meler(in Saison a, in Saison b, float t)
        {
            float L(float x, float y) => Mathf.Lerp(x, y, t);
            return new Saison
            {
                couverture = L(a.couverture, b.couverture), epaisseur = L(a.epaisseur, b.epaisseur), fonte = L(a.fonte, b.fonte), givre = L(a.givre, b.givre),
                humidite = L(a.humidite, b.humidite), feuilles = L(a.feuilles, b.feuilles), verdeur = L(a.verdeur, b.verdeur), fenetres = L(a.fenetres, b.fenetres), feux = L(a.feux, b.feux),
                feuillage = L(a.feuillage, b.feuillage), verdure = L(a.verdure, b.verdure), branches = L(a.branches, b.branches),
                ciel = L(a.ciel, b.ciel), clarteDuCiel = L(a.clarteDuCiel, b.clarteDuCiel), soleil = Color.Lerp(a.soleil, b.soleil, t), force = L(a.force, b.force),
                elevation = L(a.elevation, b.elevation), azimut = L(a.azimut, b.azimut), sol = Color.Lerp(a.sol, b.sol, t), brume = Color.Lerp(a.brume, b.brume, t),
                densite = L(a.densite, b.densite), chute = L(a.chute, b.chute), fond = L(a.fond, b.fond), opacite = L(a.opacite, b.opacite), halo = Color.Lerp(a.halo, b.halo, t),
                etroitesse = L(a.etroitesse, b.etroitesse), exposition = L(a.exposition, b.exposition), contraste = L(a.contraste, b.contraste),
                saturation = L(a.saturation, b.saturation), chaleur = L(a.chaleur, b.chaleur), vent = L(a.vent, b.vent),
            };
        }
    }
}
