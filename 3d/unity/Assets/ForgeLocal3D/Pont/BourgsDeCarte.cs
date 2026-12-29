using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Pont {
    // Les bourgs de la carte (`PlanDeBourg`) sur la carte graphique, dessinés en instances : pour chaque caméra, les bâtiments des seuls bourgs
    // qu'elle voit, un modèle après l'autre, puis leurs chemins et leurs jardins couchés sur le sol. Ils grandissent un peu moins vite que la
    // vue ne s'éloigne, puis s'effacent là où la carte se lit par ses pays. `Terre.hlsl` connaît le centre et le rayon de chacun, et la
    // butte de son château : les arbres leur laissent la place, et le sol s'y lève.
    public sealed class BourgsDeCarte : IDisposable {
        public const string SHADER = "Forge/BourgDeCarte", SHADER_DES_FUMEES = "Forge/FumeeDeCarte", SHADER_DES_ABORDS = "Forge/AbordDeCarte";
        // Sous cette demi-hauteur de vue, un bourg a sa taille ; au-delà, il grandit de cette puissance de la hauteur, et s'efface entre les deux dernières.
        public const float DEMI_VRAIE_KM = 34f, CROISSANCE = 0.52f, EFFACES_DE_KM = 125f, EFFACES_A_KM = 180f;
        // Un bâtiment se montre dans son détail quand un de ses mètres couvre au moins tant de pixels ; ses abords, quand la vue est plus basse que cette demi-hauteur.
        private const float PIXELS_PAR_METRE = 0.8f, DEMI_DES_ABORDS_KM = 90f;
        private const float CASE_KM = 60f, DEBORD_KM = 14f; private const int BOUFFEES = 12, POINTS_D_UN_CHEMIN = 4 * 6, POINTS_D_UN_JARDIN = 6 * 6 * 6;
        private static readonly int PIECES = Shader.PropertyToID("_Pieces"), PREMIERE = Shader.PropertyToID("_PremierePiece"), SUIT = Shader.PropertyToID("_Suit"), FUMEES = Shader.PropertyToID("_Fumees"), CHEMINS = Shader.PropertyToID("_Chemins"), JARDINS = Shader.PropertyToID("_Jardins"), PLANTS = Shader.PropertyToID("_Plants");
        // Ce qu'une caméra voit : les pièces de ses bourgs, rangées par modèle, ce qui les entoure, et leurs fumées.
        internal sealed class Lot { public GraphicsBuffer Pieces, Chemins, Jardins, Plants, Fumees; public int[] Debuts; public int NombreDeFumees, NombreDeChemins, NombreDeJardins, NombreDePlants; public RectInt Cases; public int Version = -1; public readonly MaterialPropertyBlock Bloc = new MaterialPropertyBlock(); }

        public BatisDeCarte Batis { get; }
        private readonly Material corps, fumee, abords; private readonly Dictionary<Camera, Lot> lots = new Dictionary<Camera, Lot>(); private readonly Dictionary<(int, int), List<PlanDeBourg>> cases = new Dictionary<(int, int), List<PlanDeBourg>>();
        private PlanDeBourg[] plans; private GraphicsBuffer centres, buttes; private int version;
        public IReadOnlyList<PlanDeBourg> Plans => plans;
        internal GraphicsBuffer Centres => centres;
        internal GraphicsBuffer Buttes => buttes;
        public int PiecesDessinees { get; private set; } // au dernier dessin
        public int TrianglesDessines { get; private set; }

        private BourgsDeCarte(BatisDeCarte batis, Shader dessin, Shader desFumees, Shader desAbords, DecorDeCarte decor) {
            Batis = batis; corps = new Material(dessin) { name = "Bourgs de la carte" }; fumee = desFumees != null ? new Material(desFumees) { name = "Fumées des bourgs" } : null; abords = desAbords != null ? new Material(desAbords) { name = "Abords des bourgs" } : null;
            corps.SetTexture("_Bati", decor.bati); var couches = new Vector4[COUCHES_MAX]; Array.Copy(decor.couchesDuBati, couches, Math.Min(COUCHES_MAX, decor.couchesDuBati.Length)); corps.SetVectorArray("_CouchesDuBati", couches);
        }
        private const int COUCHES_MAX = 32;
        // Nuls sans leur shader ou sans leurs matières : la carte se dessine sans bourgs.
        public static BourgsDeCarte Elever(PlanDeBourg[] plans, BatisDeCarte batis, DecorDeCarte decor) {
            Shader dessin = Resources.Load<Shader>("Forge/BourgDeCarte"); if (dessin == null || plans == null || batis == null || decor == null || decor.bati == null) return null;
            var b = new BourgsDeCarte(batis, dessin, Resources.Load<Shader>("Forge/FumeeDeCarte"), Resources.Load<Shader>("Forge/AbordDeCarte"), decor); b.Poser(plans); return b;
        }
        public void Poser(PlanDeBourg[] neufs) {
            plans = neufs; version++; cases.Clear(); var places = new Vector4[neufs.Length + 1]; var hauts = new Vector4[neufs.Length + 1];
            for (int l = 0; l < neufs.Length; l++) {
                PlanDeBourg p = neufs[l]; if (p == null) continue; places[l + 1] = new Vector4(p.X, p.Z, p.Rayon, p.Facon); hauts[l + 1] = new Vector4(p.Butte.est, p.Butte.nord, p.Butte.rayon, p.Coeur);
                var ici = (Mathf.FloorToInt(p.X / CASE_KM), Mathf.FloorToInt(p.Z / CASE_KM)); if (!cases.TryGetValue(ici, out var liste)) cases[ici] = liste = new List<PlanDeBourg>(); liste.Add(p);
            }
            foreach (var (tampon, valeurs) in new[] { (0, places), (1, hauts) }) {
                GraphicsBuffer avant = tampon == 0 ? centres : buttes; if (avant == null || avant.count != valeurs.Length) { avant?.Dispose(); avant = new GraphicsBuffer(GraphicsBuffer.Target.Structured, valeurs.Length, Marshal.SizeOf<Vector4>()); if (tampon == 0) centres = avant; else buttes = avant; } avant.SetData(valeurs);
            }
        }
        public void Dispose() {
            centres?.Dispose(); centres = null; buttes?.Dispose(); buttes = null; foreach (Lot lot in lots.Values) Vider(lot); lots.Clear(); Batis.Oublier();
            foreach (UnityEngine.Object o in new UnityEngine.Object[] { corps, fumee, abords }) { if (o == null) continue; if (Application.isPlaying) UnityEngine.Object.Destroy(o); else UnityEngine.Object.DestroyImmediate(o); }
        }
        private static void Vider(Lot lot) { foreach (GraphicsBuffer t in new[] { lot.Pieces, lot.Chemins, lot.Jardins, lot.Plants, lot.Fumees }) t?.Dispose(); }

        // De combien de fois un bourg est dessiné plus grand que son plan, et ce qu'il en reste, pour une vue de cette demi-hauteur.
        public static float Echelle(float demi) => Mathf.Pow(Mathf.Max(demi, DEMI_VRAIE_KM) / DEMI_VRAIE_KM, CROISSANCE);
        // De combien ses maisons sont grossies de plus, chacune sur son pied, quand la vue s'éloigne encore : une maison garde assez de pixels pour se
        // lire, et celles qui n'ont plus la place se retirent (`PlanDeBourg.Piece.Garde`).
        public const float DEMI_SANS_CHOIX_KM = 42f, GROSSIT = 0.85f;
        public static float Gros(float demi) => Mathf.Pow(Mathf.Max(demi, DEMI_SANS_CHOIX_KM) / DEMI_SANS_CHOIX_KM, GROSSIT);
        public static float Reste(float demi) => 1f - Mathf.SmoothStep(0f, 1f, (demi - EFFACES_DE_KM) / (EFFACES_A_KM - EFFACES_DE_KM));

        // Les bourgs que voit cette caméra ; nul si la vue est trop haute.
        internal Lot Voir(Camera camera, Rect vue, float demi) {
            if (Reste(demi) <= 0f) return null;
            if (!lots.TryGetValue(camera, out Lot lot)) { foreach (Camera morte in new List<Camera>(lots.Keys)) if (morte == null) { Vider(lots[morte]); lots.Remove(morte); } lots[camera] = lot = new Lot(); }
            float bord = DEBORD_KM * Echelle(demi); int i0 = Mathf.FloorToInt((vue.xMin - bord) / CASE_KM), j0 = Mathf.FloorToInt((vue.yMin - bord) / CASE_KM); var ici = new RectInt(i0, j0, Mathf.FloorToInt((vue.xMax + bord) / CASE_KM) - i0 + 1, Mathf.FloorToInt((vue.yMax + bord) / CASE_KM) - j0 + 1);
            if (lot.Version != version || !lot.Cases.Equals(ici)) { lot.Version = version; lot.Cases = ici; Rassembler(lot); } return lot;
        }
        private static bool Suit(PieceDeBourg sorte) => sorte == PieceDeBourg.Mur;
        public void Dessiner(Camera camera, Rect vue, float demi, float kmParPixel, Transform carte) {
            PiecesDessinees = TrianglesDessines = 0; Lot lot = Voir(camera, vue, demi); if (lot == null) return; var partout = new Bounds(carte.position, Vector3.one * 1e5f);
            RenderParams Avec(Material m) => new RenderParams(m) { worldBounds = partout, matProps = lot.Bloc, camera = camera, layer = SolDeCarte.COUCHE, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false };
            int niveau = BatisDeCarte.KM_PAR_METRE * Echelle(demi) / kmParPixel >= PIXELS_PAR_METRE ? 0 : 1;
            for (int s = 0; s < Batis.Modeles.Count; s++) {
                int nombre = lot.Debuts[s + 1] - lot.Debuts[s]; if (nombre == 0) continue; Preparer(lot, s); Graphics.RenderMeshPrimitives(Avec(corps), Batis.Maillage(s, niveau), 0, nombre); PiecesDessinees += nombre; TrianglesDessines += nombre * Batis.Triangles(s, niveau);
            }
            if (abords != null && demi < DEMI_DES_ABORDS_KM) {
                lot.Bloc.Clear(); if (lot.NombreDeJardins > 0) { lot.Bloc.SetBuffer(JARDINS, lot.Jardins); lot.Bloc.SetFloat(SUIT, 1f); Graphics.RenderPrimitives(Avec(abords), MeshTopology.Triangles, POINTS_D_UN_JARDIN, lot.NombreDeJardins); }
                lot.Bloc.Clear(); if (lot.NombreDeChemins > 0) { lot.Bloc.SetBuffer(CHEMINS, lot.Chemins); lot.Bloc.SetFloat(SUIT, 0f); Graphics.RenderPrimitives(Avec(abords), MeshTopology.Triangles, POINTS_D_UN_CHEMIN, lot.NombreDeChemins); }
            }
            if (lot.NombreDeFumees == 0 || fumee == null) return;
            lot.Bloc.Clear(); lot.Bloc.SetBuffer(FUMEES, lot.Fumees); Graphics.RenderPrimitives(Avec(fumee), MeshTopology.Triangles, 6 * BOUFFEES, lot.NombreDeFumees);
        }
        // Les mêmes bâtiments, vus de la lumière, dans leur forme la plus simple.
        internal void Porter(CommandBuffer ordres, Camera camera, Rect vue, float demi) {
            Lot lot = Voir(camera, vue, demi); if (lot == null) return; passeDesOmbres = passeDesOmbres < 0 ? corps.FindPass("Porter") : passeDesOmbres;
            for (int s = 0; s < Batis.Modeles.Count; s++) { int nombre = lot.Debuts[s + 1] - lot.Debuts[s]; if (nombre == 0) continue; Preparer(lot, s); ordres.DrawMeshInstancedProcedural(Batis.Maillage(s, 1), 0, corps, passeDesOmbres, nombre, lot.Bloc); }
        }
        private int passeDesOmbres = -1;
        private void Preparer(Lot lot, int modele) { lot.Bloc.Clear(); lot.Bloc.SetBuffer(PIECES, lot.Pieces); lot.Bloc.SetFloat(PREMIERE, lot.Debuts[modele]); lot.Bloc.SetFloat(SUIT, Suit(Batis.Modeles[modele].Sorte) ? 1f : 0f); }
        private void Rassembler(Lot lot) {
            var parModele = new List<PlanDeBourg.Piece>[Batis.Modeles.Count]; var feux = new List<Vector4>(); var chemins = new List<PlanDeBourg.Troncon>(); var jardins = new List<PlanDeBourg.Enclos>(); var plants = new List<PlanDeBourg.Plant>();
            for (int j = lot.Cases.yMin; j < lot.Cases.yMax; j++) for (int i = lot.Cases.xMin; i < lot.Cases.xMax; i++) {
                if (!cases.TryGetValue((i, j), out var bourgs)) continue;
                foreach (PlanDeBourg b in bourgs) { foreach (var (modele, piece) in b.Pieces) (parModele[modele] ??= new List<PlanDeBourg.Piece>()).Add(piece); foreach (var (x, z, feu) in b.Fumees) feux.Add(new Vector4(b.X, b.Z, x, feu ? z : z + 1000f)); chemins.AddRange(b.Chemins); jardins.AddRange(b.Jardins); plants.AddRange(b.Plants); }
            }
            var toutes = new List<PlanDeBourg.Piece>(); lot.Debuts = new int[parModele.Length + 1]; for (int s = 0; s < parModele.Length; s++) { lot.Debuts[s] = toutes.Count; if (parModele[s] != null) toutes.AddRange(parModele[s]); } lot.Debuts[parModele.Length] = toutes.Count;
            Verser(ref lot.Pieces, toutes); Verser(ref lot.Fumees, feux); Verser(ref lot.Chemins, chemins); Verser(ref lot.Jardins, jardins); Verser(ref lot.Plants, plants); lot.NombreDeFumees = feux.Count; lot.NombreDeChemins = chemins.Count; lot.NombreDeJardins = jardins.Count; lot.NombreDePlants = plants.Count;
        }
        private static void Verser<T>(ref GraphicsBuffer tampon, List<T> liste) where T : struct {
            if (liste.Count == 0) return; if (tampon == null || tampon.count < liste.Count) { tampon?.Dispose(); tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, Mathf.Max(64, liste.Count * 3 / 2), Marshal.SizeOf<T>()); }
            tampon.SetData(liste);
        }
    }
}
