using System;
using System.Collections.Generic;
using UnityEngine;

namespace Forge.Pont {
    // Les villes en miniature que la carte montre tant que les bourgs eux-mêmes ne se dessinent pas : une image debout face à la caméra, prise dans la planche que
    // le code peint (`3d/local3d/carte/encres.py`), et contre le mur d'une capitale l'écu de son pays. Sa façon de bâtir suit le climat et le culte servis, comme les maisons
    // de `PlanDeBourg` ; sa taille, ce que l'appelant sait d'elle. Une image se compte en côtés de sa case, son pied à 0 : le transform qui la porte en donne le côté, en km.
    public sealed class VignettesDeCarte : IDisposable {
        public const string SHADER = "Forge/VilleDeCarte";
        // La façon des terres orthodoxes, une rangée de la planche après les quatre de `PlanDeBourg`.
        public const int COUPOLES = 4;
        // Les tailles : un bourg et son église, une ville close, une cité ; puis un château sur sa butte.
        public const int TAILLE_MAX = 3, CHATEAU = 4;
        // L'écu, en côtés de la case : son bord droit, son pied et sa largeur, celle d'un pays sans suzerain puis celle d'un vassal ; il a les proportions de son image.
        public const float DROITE_DE_L_ECU = -0.25f, PIED_DE_L_ECU = -0.10f, LARGEUR_DE_L_ECU = 0.54f, LARGEUR_D_UN_VASSAL = 0.43f;
        public static float LargeurDeLEcu(bool souverain) => souverain ? LARGEUR_DE_L_ECU : LARGEUR_D_UN_VASSAL;
        private const float LARGE = 4f, RETRAIT_TX = 1.5f; // de quoi ne jamais écarter une image dont le sommet est dans la vue ; ce qu'on laisse au bord d'une case
        private static readonly float[] DEMI_LARGEURS = { 0f, 0.37f, 0.42f, 0.49f, 0.41f }, HAUTEURS = { 0f, 0.48f, 0.58f, 0.74f, 0.72f };
        // Ce qu'une ville de cette taille occupe dans sa case : sa demi-largeur, et sa hauteur au-dessus de son pied.
        public static float DemiLargeur(int taille) => DEMI_LARGEURS[Mathf.Clamp(taille, 1, CHATEAU)];
        public static float Hauteur(int taille) => HAUTEURS[Mathf.Clamp(taille, 1, CHATEAU)];

        private readonly DecorDeCarte decor; private readonly Dictionary<int, Mesh> villes = new Dictionary<int, Mesh>(); private readonly Mesh[] ecus = new Mesh[2];
        // La matière des villes, et celle des écus, dessinés juste après elles ; chaque écu y met son image par `IMAGE`.
        public Material DesVilles { get; } public Material DesEcus { get; }
        public static readonly int IMAGE = Shader.PropertyToID("_MainTex"); private static readonly int RESTE = Shader.PropertyToID("_Reste");

        private VignettesDeCarte(DecorDeCarte decor, Shader shader) {
            this.decor = decor; DesVilles = new Material(shader) { name = "Villes de la carte" }; DesVilles.SetTexture(IMAGE, decor.villes);
            DesEcus = new Material(shader) { name = "Écus de la carte" }; DesEcus.renderQueue = shader.renderQueue + 1;
        }
        public static VignettesDeCarte Peindre() {
            Shader shader = Resources.Load<Shader>(SHADER); var decor = Resources.Load<DecorDeCarte>(DecorDeCarte.RESSOURCE);
            if (shader == null || decor == null || decor.villes == null) throw new InvalidOperationException("la planche des villes de la carte manque : jouer la fabrique du décor (`FabriqueDuDecor`)"); return new VignettesDeCarte(decor, shader);
        }
        public void Dispose() { foreach (Mesh m in villes.Values) Oter(m); villes.Clear(); foreach (Mesh m in ecus) Oter(m); Oter(DesVilles); Oter(DesEcus); }
        private static void Oter(UnityEngine.Object o) { if (o == null) return; if (Application.isPlaying) UnityEngine.Object.Destroy(o); else UnityEngine.Object.DestroyImmediate(o); }

        // La part du côté d'une image qui est sous le pied de la ville.
        public float Pied => decor.pied;
        // Ce que la vue proche laisse des villes et des écus, de 1 à 0.
        public float Reste { set { DesVilles.SetFloat(RESTE, value); DesEcus.SetFloat(RESTE, value); } }

        // La façon de bâtir d'une terre : les coupoles des orthodoxes, les terrasses et le minaret des musulmans, et chez les catholiques celle de leur climat ; en terre
        // catholique, un pays sec bâtit comme le Midi.
        public static int FaconDe(CelluleDuPaysage terre) {
            if (terre == null) return PlanDeBourg.TEMPERE; if (terre.Culte == PaysageLu.ORTHODOXE) return COUPOLES; if (terre.Culte == PaysageLu.MUSULMANE) return PlanDeBourg.ARIDE;
            int facon = PlanDeBourg.FaconDe(terre.PluieMm / 1000.0, terre.TemperatureMoyenneC); return facon == PlanDeBourg.ARIDE ? PlanDeBourg.MIDI : facon;
        }

        // L'image d'une ville ; `rang` choisit entre les images d'une même taille. La même, demandée deux fois, est le même maillage.
        public Mesh Ville(int facon, int taille, int rang) {
            facon = Mathf.Clamp(facon, 0, decor.rangeesDesVilles - 1); taille = Mathf.Clamp(taille, 1, CHATEAU); int colonne = (taille - 1) * decor.variantes + ((rang % decor.variantes) + decor.variantes) % decor.variantes, cle = facon * decor.colonnesDesVilles + colonne;
            if (villes.TryGetValue(cle, out Mesh deja) && deja != null) return deja;
            float large = decor.colonnesDesVilles, haut = decor.rangeesDesVilles, bu = RETRAIT_TX / decor.villes.width, bv = RETRAIT_TX / decor.villes.height;
            return villes[cle] = Carre((facon == COUPOLES ? "Ville à coupoles" : "Ville de façon " + facon) + ", " + (taille == CHATEAU ? "château" : "taille " + taille), new Rect(-0.5f, -decor.pied, 1f, 1f), Rect.MinMaxRect(colonne / large + bu, 1f - (facon + 1) / haut + bv, (colonne + 1) / large - bu, 1f - facon / haut - bv));
        }
        // Le carré d'un écu, à la place qu'il a contre le mur de sa ville ; `proportion` : sa hauteur pour une largeur.
        public Mesh Ecu(float proportion, bool souverain) {
            int k = souverain ? 0 : 1; if (ecus[k] != null) return ecus[k]; float large = LargeurDeLEcu(souverain);
            return ecus[k] = Carre(souverain ? "Écu d'un souverain" : "Écu d'un vassal", new Rect(DROITE_DE_L_ECU - large, PIED_DE_L_ECU, large, large * proportion), new Rect(0f, 0f, 1f, 1f));
        }
        private static Mesh Carre(string nom, Rect ou, Rect image) {
            var m = new Mesh { name = nom, vertices = new[] { new Vector3(ou.xMin, ou.yMin), new Vector3(ou.xMax, ou.yMin), new Vector3(ou.xMin, ou.yMax), new Vector3(ou.xMax, ou.yMax) }, uv = new[] { image.min, new Vector2(image.xMax, image.yMin), new Vector2(image.xMin, image.yMax), image.max }, triangles = new[] { 0, 2, 1, 1, 2, 3 } };
            m.bounds = new Bounds(Vector3.zero, Vector3.one * LARGE); return m;
        }
    }
}
