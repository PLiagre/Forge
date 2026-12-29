using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Pont {
    // Les bourgs de la carte (`PlanDeBourg`) sur la carte graphique, dessinés en instances : pour chaque caméra, les pièces des seuls bourgs
    // qu'elle voit, une sorte après l'autre. Ils grandissent un peu moins vite que la vue ne s'éloigne, puis s'effacent là où la
    // carte se lit par ses pays. `Terre.hlsl` connaît le centre et le rayon de chacun : les arbres leur laissent la place, et le sol s'y bat.
    public sealed class BourgsDeCarte : IDisposable {
        public const string SHADER = "Forge/BourgDeCarte", SHADER_DES_FUMEES = "Forge/FumeeDeCarte";
        // Sous cette demi-hauteur de vue, un bourg a sa taille ; au-delà, il grandit de cette puissance de la hauteur, et s'efface entre les deux dernières.
        public const float DEMI_VRAIE_KM = 34f, CROISSANCE = 0.52f, EFFACES_DE_KM = 125f, EFFACES_A_KM = 180f;
        private const float CASE_KM = 60f, DEBORD_KM = 14f; private const int BOUFFEES = 12;
        private static readonly int SORTES = Enum.GetValues(typeof(PieceDeBourg)).Length, PIECES = Shader.PropertyToID("_Pieces"), PREMIERE = Shader.PropertyToID("_PremierePiece"), FUMEES = Shader.PropertyToID("_Fumees");
        // Ce qu'une caméra voit : les pièces de ses bourgs, rangées par sorte, et leurs fumées.
        private sealed class Lot { public GraphicsBuffer Pieces, Fumees; public readonly int[] Debuts = new int[SORTES + 1]; public int NombreDeFumees; public RectInt Cases; public int Version = -1; public MaterialPropertyBlock Bloc = new MaterialPropertyBlock(); }

        private readonly Mesh[] formes = new Mesh[SORTES]; private readonly Material corps, ombre, fumee; private readonly Dictionary<Camera, Lot> lots = new Dictionary<Camera, Lot>(); private readonly Dictionary<(int, int), List<PlanDeBourg>> cases = new Dictionary<(int, int), List<PlanDeBourg>>();
        private PlanDeBourg[] plans; private GraphicsBuffer centres; private int version;
        public IReadOnlyList<PlanDeBourg> Plans => plans;
        internal GraphicsBuffer Centres => centres;
        public int PiecesDessinees { get; private set; } // au dernier dessin

        private BourgsDeCarte(Shader dessin, Shader desFumees) {
            corps = new Material(dessin) { name = "Bourgs de la carte" }; ombre = new Material(dessin) { name = "Ombres des bourgs", renderQueue = (int)RenderQueue.Geometry - 5 }; fumee = desFumees != null ? new Material(desFumees) { name = "Fumées des bourgs" } : null;
            corps.SetShaderPassEnabled("Ombre", false); foreach (string passe in new[] { "UniversalForward", "DepthOnly" }) ombre.SetShaderPassEnabled(passe, false); ombre.SetShaderPassEnabled("Ombre", true);
        }
        // Nuls sans leur shader : la carte se dessine sans bourgs.
        public static BourgsDeCarte Elever(PlanDeBourg[] plans) {
            Shader dessin = Resources.Load<Shader>("Forge/BourgDeCarte"); if (dessin == null || plans == null) return null;
            var b = new BourgsDeCarte(dessin, Resources.Load<Shader>("Forge/FumeeDeCarte")); b.Poser(plans); return b;
        }
        public void Poser(PlanDeBourg[] neufs) {
            plans = neufs; version++; cases.Clear(); var places = new Vector4[neufs.Length + 1];
            for (int l = 0; l < neufs.Length; l++) {
                PlanDeBourg p = neufs[l]; if (p == null) continue; places[l + 1] = new Vector4(p.X, p.Z, p.Rayon, p.Facon);
                var ici = (Mathf.FloorToInt(p.X / CASE_KM), Mathf.FloorToInt(p.Z / CASE_KM)); if (!cases.TryGetValue(ici, out var liste)) cases[ici] = liste = new List<PlanDeBourg>(); liste.Add(p);
            }
            if (centres == null || centres.count != places.Length) { centres?.Dispose(); centres = new GraphicsBuffer(GraphicsBuffer.Target.Structured, places.Length, Marshal.SizeOf<Vector4>()); }
            centres.SetData(places);
        }
        public void Dispose() {
            centres?.Dispose(); centres = null; foreach (Lot lot in lots.Values) { lot.Pieces?.Dispose(); lot.Fumees?.Dispose(); } lots.Clear();
            foreach (UnityEngine.Object o in new UnityEngine.Object[] { corps, ombre, fumee }) Detruire(o); foreach (Mesh m in formes) Detruire(m);
        }
        private static void Detruire(UnityEngine.Object o) { if (o == null) return; if (Application.isPlaying) UnityEngine.Object.Destroy(o); else UnityEngine.Object.DestroyImmediate(o); }

        // De combien de fois un bourg est dessiné plus grand que son plan, et ce qu'il en reste, pour une vue de cette demi-hauteur.
        public static float Echelle(float demi) => Mathf.Pow(Mathf.Max(demi, DEMI_VRAIE_KM) / DEMI_VRAIE_KM, CROISSANCE);
        public static float Reste(float demi) => 1f - Mathf.SmoothStep(0f, 1f, (demi - EFFACES_DE_KM) / (EFFACES_A_KM - EFFACES_DE_KM));

        public void Dessiner(Camera camera, Rect vue, float demi, Transform carte) {
            PiecesDessinees = 0; if (Reste(demi) <= 0f) return;
            if (!lots.TryGetValue(camera, out Lot lot)) { foreach (Camera morte in new List<Camera>(lots.Keys)) if (morte == null) { lots[morte].Pieces?.Dispose(); lots[morte].Fumees?.Dispose(); lots.Remove(morte); } lots[camera] = lot = new Lot(); }
            float bord = DEBORD_KM * Echelle(demi); int i0 = Mathf.FloorToInt((vue.xMin - bord) / CASE_KM), j0 = Mathf.FloorToInt((vue.yMin - bord) / CASE_KM); var ici = new RectInt(i0, j0, Mathf.FloorToInt((vue.xMax + bord) / CASE_KM) - i0 + 1, Mathf.FloorToInt((vue.yMax + bord) / CASE_KM) - j0 + 1);
            if (lot.Version != version || !lot.Cases.Equals(ici)) { lot.Version = version; lot.Cases = ici; Rassembler(lot); }
            var partout = new Bounds(carte.position, Vector3.one * 1e5f); int couche = SolDeCarte.COUCHE;
            for (int s = 0; s < SORTES; s++) {
                int nombre = lot.Debuts[s + 1] - lot.Debuts[s]; if (nombre == 0) continue; if (formes[s] == null) formes[s] = FormesDeBourg.Tailler((PieceDeBourg)s);
                lot.Bloc.Clear(); lot.Bloc.SetBuffer(PIECES, lot.Pieces); lot.Bloc.SetFloat(PREMIERE, lot.Debuts[s]);
                foreach (Material m in new[] { ombre, corps }) Graphics.RenderMeshPrimitives(new RenderParams(m) { worldBounds = partout, matProps = lot.Bloc, camera = camera, layer = couche, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false }, formes[s], 0, nombre);
                PiecesDessinees += nombre;
            }
            if (lot.NombreDeFumees == 0 || fumee == null) return;
            lot.Bloc.Clear(); lot.Bloc.SetBuffer(FUMEES, lot.Fumees);
            Graphics.RenderPrimitives(new RenderParams(fumee) { worldBounds = partout, matProps = lot.Bloc, camera = camera, layer = couche, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false }, MeshTopology.Triangles, 6 * BOUFFEES, lot.NombreDeFumees);
        }
        private void Rassembler(Lot lot) {
            var parSorte = new List<PlanDeBourg.Piece>[SORTES]; var feux = new List<Vector4>();
            for (int j = lot.Cases.yMin; j < lot.Cases.yMax; j++) for (int i = lot.Cases.xMin; i < lot.Cases.xMax; i++) {
                if (!cases.TryGetValue((i, j), out var bourgs)) continue;
                foreach (PlanDeBourg b in bourgs) { foreach (var (sorte, piece) in b.Pieces) (parSorte[(int)sorte] ??= new List<PlanDeBourg.Piece>()).Add(piece); foreach (var (x, z, feu) in b.Fumees) feux.Add(new Vector4(b.X, b.Z, x, feu ? z : z + 1000f)); }
            }
            var toutes = new List<PlanDeBourg.Piece>(); for (int s = 0; s < SORTES; s++) { lot.Debuts[s] = toutes.Count; if (parSorte[s] != null) toutes.AddRange(parSorte[s]); } lot.Debuts[SORTES] = toutes.Count;
            Verser(ref lot.Pieces, toutes, Marshal.SizeOf<PlanDeBourg.Piece>()); Verser(ref lot.Fumees, feux, Marshal.SizeOf<Vector4>()); lot.NombreDeFumees = feux.Count;
        }
        private static void Verser<T>(ref GraphicsBuffer tampon, List<T> liste, int taille) where T : struct {
            if (liste.Count == 0) return; if (tampon == null || tampon.count < liste.Count) { tampon?.Dispose(); tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, Mathf.Max(64, liste.Count * 3 / 2), taille); }
            tampon.SetData(liste);
        }
    }
}
