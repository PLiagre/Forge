using UnityEngine;

namespace Forge.Montagne
{
    // L'état du décor à un jour de l'année : ce que la neige couvre, la lumière, la brume, le ciel, les champs. Une suite de nombres
    // qui se mêlent : passer d'un jour au suivant ne change jamais rien d'un coup. `DuJour` donne celui d'une date du monde.
    public struct Saison
    {
        public float couverture, epaisseur, fonte, givre;       // la neige : part couverte, mètres au sol, fonte, givre des arbres
        public float humidite, feuilles, verdeur, fenetres;     // le sol mouillé, les feuilles tombées, l'herbe verte, la lumière des fenêtres
        public float feux;                                      // la part des cheminées qui fument
        public float feuillage, verdure, branches;              // les arbres : feuilles encore tenues, leur vert, neige sur les branches
        public float epis, blondeur, moisson;                   // les blés : leur hauteur, leur or, la part des lanières déjà fauchées
        public float labours, meules, fleurs;                   // les lanières labourées et semées depuis la moisson, les meules dehors, les fleurs des prés
        public float tonte;                                     // ce que les bêtes ont tondu des hautes herbes
        public float pleine;                                    // la neige tient jusque sur les prés que le vent balaie
        public float ciel;                                      // 0, le ciel d'hiver ; 1, celui d'automne
        public float clarteDuCiel;                              // ce que vaut sa lumière moyenne
        public Color soleil; public float force, elevation, azimut; // le soleil : couleur, éclairement, hauteur, direction d'où il vient
        public Color sol;                                       // la lumière que le sol renvoie, comme une couleur
        public Color brume; public float densite, chute, fond, opacite; // la brume : couleur, densité par mètre au sol, hauteur de chute
        public float nappe;                                     // la brume du matin, couchée au fond de la vallée
        public Color halo; public float etroitesse;             // sa clarté vers le soleil
        public float exposition, contraste, saturation, chaleur; // la pellicule
        public float vent;

        public static readonly Saison Hiver = Cultiver(new Saison
        {
            couverture = 0.82f, epaisseur = 0.13f, fonte = 0.35f, givre = 0.34f, humidite = 0.45f, feuilles = 0.1f, verdeur = 0.12f, fenetres = 0.5f, feux = 0.86f,
            feuillage = 0.05f, verdure = 0, branches = 0.5f,
            ciel = 0, clarteDuCiel = 0.66f, soleil = new Color(1.0f, 0.87f, 0.72f), force = 2.7f, elevation = 21, azimut = 205,
            sol = new Color(0.62f, 0.64f, 0.68f), brume = new Color(0.50f, 0.555f, 0.63f), densite = 0.0006f, chute = 130, fond = 0.00005f, opacite = 0.93f, nappe = 0.12f,
            halo = new Color(0.42f, 0.35f, 0.28f), etroitesse = 9, exposition = -0.2f, contraste = 24, saturation = -6, chaleur = -6, vent = 0.5f,
        }, epis: 0.02f, blondeur: 0, moisson: 0, labours: 1, meules: 0.8f, fleurs: 0);

        public static readonly Saison Automne = Cultiver(new Saison
        {
            couverture = 0, epaisseur = 0, fonte = 0, givre = 0, humidite = 0.42f, feuilles = 0.45f, verdeur = 0.6f, fenetres = 0.12f, feux = 0.45f,
            feuillage = 0.88f, verdure = 0.18f, branches = 0,
            ciel = 1, clarteDuCiel = 0.85f, soleil = new Color(1.0f, 0.80f, 0.58f), force = 3.3f, elevation = 26, azimut = 212,
            sol = new Color(0.20f, 0.17f, 0.12f), brume = new Color(0.52f, 0.58f, 0.66f), densite = 0.00055f, chute = 85, fond = 0.00004f, opacite = 0.93f, nappe = 0.85f,
            halo = new Color(0.8f, 0.62f, 0.4f), etroitesse = 12, exposition = -0.02f, contraste = 18, saturation = -4, chaleur = 6, vent = 0.6f,
        }, epis: 0, blondeur: 1, moisson: 1, labours: 1, meules: 1, fleurs: 0);

        static Saison Cultiver(Saison s, float epis, float blondeur, float moisson, float labours, float meules, float fleurs)
        {
            s.epis = epis; s.blondeur = blondeur; s.moisson = moisson; s.labours = labours; s.meules = meules; s.fleurs = fleurs; return s;
        }

        // Le reste de l'année reprend le décor d'automne, reverdi : même ciel, même lumière à peine plus haute.
        static Saison Reverdir(float verdeur, float feuillage, float humidite, float elevation, float feux, float nappe)
        {
            var s = Automne; s.verdeur = verdeur; s.feuillage = feuillage; s.verdure = 1; s.feuilles = 0; s.humidite = humidite; s.elevation = elevation; s.feux = feux; s.nappe = nappe; s.fenetres = 0.05f;
            s.soleil = new Color(1.0f, 0.90f, 0.76f); s.force = 3.5f; s.sol = new Color(0.17f, 0.19f, 0.10f); s.brume = new Color(0.50f, 0.585f, 0.68f); s.densite = 0.0004f;
            s.halo = new Color(0.62f, 0.52f, 0.38f); s.chaleur = 3; s.saturation = 0; s.exposition = -0.08f; s.vent = 0.5f; return s;
        }

        // Le redoux : la neige s'en va par plaques, tout est mouillé, rien n'a encore poussé.
        static Saison Redoux()
        {
            var s = Meler(Automne, Hiver, 0.5f); s.couverture = 0.14f; s.epaisseur = 0.02f; s.fonte = 0.95f; s.givre = 0; s.branches = 0; s.humidite = 0.85f; s.feuilles = 0.2f; s.verdeur = 0.26f;
            s.fenetres = 0.28f; s.feux = 0.72f; s.feuillage = 0.03f; s.verdure = 1; s.nappe = 0.35f; s.elevation = 26; s.azimut = 208; return s;
        }
        // Novembre : les feuilles sont à terre, le ciel descend.
        static Saison Novembre()
        {
            var s = Meler(Automne, Hiver, 0.42f); s.couverture = 0; s.epaisseur = 0; s.fonte = 0; s.givre = 0.06f; s.branches = 0; s.humidite = 0.7f; s.feuilles = 0.7f; s.verdeur = 0.4f;
            s.fenetres = 0.34f; s.feux = 0.74f; s.feuillage = 0.26f; s.verdure = 0.06f; s.nappe = 0.6f; return s;
        }
        // La première neige tient mal : mince, trouée, elle fond à midi.
        static Saison PremiereNeige()
        {
            var s = Meler(Automne, Hiver, 0.8f); s.couverture = 0.44f; s.epaisseur = 0.05f; s.fonte = 0.55f; s.givre = 0.2f; s.branches = 0.22f; s.feuilles = 0.4f; s.verdeur = 0.26f;
            s.feuillage = 0.1f; s.verdure = 0.02f; s.nappe = 0.3f; return s;
        }

        // Les jours où le décor est tout entier d'une saison ; entre deux, il passe de l'une à l'autre. À la hauteur de Chambéry, la
        // neige tient de la mi-décembre à la fin de février, les blés se coupent de la mi-juillet à la mi-août, on laboure et l'on sème en
        // septembre, les hêtres roussissent en octobre (niveau 2).
        static readonly (float jour, Saison etat)[] ANNEE =
        {
            (20, Hiver), (52, Hiver),
            (78, Cultiver(Redoux(), 0.1f, 0, 0, 1, 0.4f, 0)),
            (105, Cultiver(Reverdir(0.72f, 0.3f, 0.5f, 31, 0.5f, 0.45f), 0.3f, 0, 0, 1, 0.1f, 0.8f)),
            (135, Cultiver(Reverdir(1, 0.92f, 0.4f, 36, 0.3f, 0.3f), 0.72f, 0, 0, 1, 0, 1)),
            (172, Cultiver(Reverdir(0.95f, 1, 0.22f, 39, 0.22f, 0.1f), 1, 0.45f, 0, 1, 0.25f, 0.45f)),
            (196, Cultiver(Reverdir(0.82f, 1, 0.14f, 39, 0.2f, 0.06f), 1, 1, 0, 0, 0.5f, 0.2f)), // le labour de l'an passé a disparu sous les blés
            (232, Cultiver(Reverdir(0.72f, 1, 0.18f, 35, 0.22f, 0.18f), 0, 1, 1, 0, 1, 0.1f)),
            (262, Cultiver(Meler(Reverdir(0.72f, 1, 0.3f, 31, 0.3f, 0.5f), Automne, 0.3f), 0, 1, 1, 0.35f, 1, 0)),
            (288, Automne), (302, Automne),
            (324, Cultiver(Novembre(), 0, 0.7f, 1, 1, 1, 0)), (342, Cultiver(PremiereNeige(), 0, 0.4f, 0.5f, 1, 0.9f, 0)), (358, Hiver),
        };
        public const int JOURS = 365; // l'année du monde : il n'en compte pas de bissextile

        // Le décor d'un jour de l'année, compté de 1 ; une fraction de jour est entre deux. Après le dernier vient le premier.
        public static Saison DuJour(float jour)
        {
            float j = Mathf.Repeat(jour, JOURS); int n = ANNEE.Length, k = 0; while (k < n && ANNEE[k].jour <= j) k++;
            var avant = ANNEE[(k + n - 1) % n]; var apres = ANNEE[k % n];
            float t = Mathf.Repeat(j - avant.jour, JOURS) / Mathf.Repeat(apres.jour - avant.jour, JOURS);
            var s = Meler(avant.etat, apres.etat, t * t * (3 - 2 * t));
            // On moissonne les blés debout : leur hauteur reste celle de juillet jusqu'à la faux, et c'est la part fauchée qui avance.
            if (avant.etat.moisson < 0.5f && apres.etat.moisson > 0.5f) s.epis = avant.etat.epis;
            return s;
        }

        public static Saison Meler(in Saison a, in Saison b, float t)
        {
            float L(float x, float y) => Mathf.Lerp(x, y, t);
            return new Saison
            {
                couverture = L(a.couverture, b.couverture), epaisseur = L(a.epaisseur, b.epaisseur), fonte = L(a.fonte, b.fonte), givre = L(a.givre, b.givre),
                humidite = L(a.humidite, b.humidite), feuilles = L(a.feuilles, b.feuilles), verdeur = L(a.verdeur, b.verdeur), fenetres = L(a.fenetres, b.fenetres), feux = L(a.feux, b.feux),
                feuillage = L(a.feuillage, b.feuillage), verdure = L(a.verdure, b.verdure), branches = L(a.branches, b.branches),
                epis = L(a.epis, b.epis), blondeur = L(a.blondeur, b.blondeur), moisson = L(a.moisson, b.moisson), labours = L(a.labours, b.labours), meules = L(a.meules, b.meules), fleurs = L(a.fleurs, b.fleurs), tonte = L(a.tonte, b.tonte), pleine = L(a.pleine, b.pleine),
                ciel = L(a.ciel, b.ciel), clarteDuCiel = L(a.clarteDuCiel, b.clarteDuCiel), soleil = Color.Lerp(a.soleil, b.soleil, t), force = L(a.force, b.force),
                elevation = L(a.elevation, b.elevation), azimut = L(a.azimut, b.azimut), sol = Color.Lerp(a.sol, b.sol, t), brume = Color.Lerp(a.brume, b.brume, t),
                densite = L(a.densite, b.densite), chute = L(a.chute, b.chute), fond = L(a.fond, b.fond), opacite = L(a.opacite, b.opacite), nappe = L(a.nappe, b.nappe), halo = Color.Lerp(a.halo, b.halo, t),
                etroitesse = L(a.etroitesse, b.etroitesse), exposition = L(a.exposition, b.exposition), contraste = L(a.contraste, b.contraste),
                saturation = L(a.saturation, b.saturation), chaleur = L(a.chaleur, b.chaleur), vent = L(a.vent, b.vent),
            };
        }
    }
}
