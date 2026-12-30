using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // L'herbe autour de la caméra, en trois anneaux de moins en moins serrés, et les hautes herbes en deux autres, plus larges. Chaque anneau est fait de carreaux calés sur le
    // monde ; on ne dessine que ceux que la caméra voit. Où l'herbe pousse, le shader le lit dans les masques du sol.
    public sealed class Herbe : MonoBehaviour
    {
        const float CARREAU = 9.6f;
        // Le pas entre deux touffes, et l'anneau qu'elles couvrent : naissance, pleine taille, déclin, fin.
        static readonly (float pas, Vector4 anneau)[] ANNEAUX =
        {
            (0.2f, new Vector4(-2, -1, 14, 20)), (0.32f, new Vector4(13, 19, 34, 44)), (0.6f, new Vector4(32, 43, 76, 96)),
        };
        static readonly (float pas, Vector4 anneau)[] ANNEAUX_HAUTS = { (0.62f, new Vector4(-2, -1, 40, 56)), (1.2f, new Vector4(38, 55, 150, 190)) };
        static readonly int CARREAU_LU = Shader.PropertyToID("_Carreau"), ANNEAU = Shader.PropertyToID("_Anneau");

        Material materiau, haute; Mesh touffe, croix; MaterialPropertyBlock bloc; SolDeMontagne sol;
        readonly Plane[] plans = new Plane[6];

        public void Preparer(ReglagesDeMontagne reglages, SolDeMontagne sol)
        {
            this.sol = sol;
            materiau = new Material(reglages.shaderHerbe) { name = "Herbe" };
            haute = new Material(reglages.shaderHerbeHaute) { name = "Herbe haute" }; haute.SetTexture("_Planche", reglages.arbres.planche);
            croix = Croiser(); touffe = Tresser(); bloc = new MaterialPropertyBlock();
            RenderPipelineManager.beginCameraRendering += Dessiner;
        }

        // Une touffe : neuf brins courbes en éventail, cinq sommets chacun.
        static Mesh Tresser()
        {
            var points = new List<Vector3>(); var uv = new List<Vector2>(); var t = new List<int>(); var tirage = new System.Random(5);
            float U(float a, float b) => a + (b - a) * (float)tirage.NextDouble();
            for (int b = 0; b < 9; b++)
            {
                float a = b * 2.4f + U(-0.4f, 0.4f), r = U(0.05f, 0.75f), penche = U(0.25f, 0.95f), haut = U(0.6f, 1.05f), demi = U(0.035f, 0.055f), h = (float)tirage.NextDouble();
                var pied = new Vector3(Mathf.Cos(a), 0, Mathf.Sin(a)) * r; var vers = new Vector3(Mathf.Cos(a + U(-0.7f, 0.7f)), 0, Mathf.Sin(a + U(-0.7f, 0.7f)));
                var cote = new Vector3(-vers.z, 0, vers.x) * demi; int s = points.Count;
                Vector3 Le(float k) => pied + vers * (penche * k * k) + Vector3.up * (haut * (k - 0.22f * k * k * penche));
                points.Add(Le(0) - cote); points.Add(Le(0) + cote); points.Add(Le(0.5f) - cote * 0.8f); points.Add(Le(0.5f) + cote * 0.8f); points.Add(Le(1));
                foreach (float k in new[] { 0, 0, 0.5f, 0.5f, 1 }) uv.Add(new Vector2(k, h));
                t.AddRange(new[] { s, s + 2, s + 1, s + 1, s + 2, s + 3, s + 2, s + 4, s + 3 });
            }
            var m = new Mesh { name = "Touffe d'herbe" };
            m.SetVertices(points); m.SetUVs(0, uv); m.SetTriangles(t, 0); m.UploadMeshData(true);
            return m;
        }

        // Deux cartes debout, en croix, larges de deux et hautes d'un.
        static Mesh Croiser()
        {
            var m = new Mesh { name = "Hautes herbes" };
            m.SetVertices(new[] { new Vector3(-0.6f, 0, 0), new Vector3(0.6f, 0, 0), new Vector3(-0.6f, 1, 0), new Vector3(0.6f, 1, 0), new Vector3(0, 0, -0.6f), new Vector3(0, 0, 0.6f), new Vector3(0, 1, -0.6f), new Vector3(0, 1, 0.6f) });
            m.SetUVs(0, new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1), new Vector2(1, 0), new Vector2(0, 0), new Vector2(1, 1), new Vector2(0, 1) });
            m.SetTriangles(new[] { 0, 2, 1, 1, 2, 3, 4, 6, 5, 5, 6, 7 }, 0); m.UploadMeshData(true); return m;
        }

        void Dessiner(ScriptableRenderContext _, Camera camera)
        {
            if (!isActiveAndEnabled || sol == null || sol.Largeur <= 0 || camera.cameraType == CameraType.Preview || camera.cameraType == CameraType.Reflection) return;
            Vector3 oeil = camera.transform.position; float dessus = oeil.y - sol.Hauteur(oeil.x, oeil.z);
            GeometryUtility.CalculateFrustumPlanes(camera, plans);
            if (dessus < ANNEAUX[ANNEAUX.Length - 1].anneau.w) Semer(camera, oeil, dessus, ANNEAUX, materiau, touffe, CARREAU);
            if (dessus < ANNEAUX_HAUTS[ANNEAUX_HAUTS.Length - 1].anneau.w) Semer(camera, oeil, 0, ANNEAUX_HAUTS, haute, croix, CARREAU * 2);
        }

        // `dessus` : la hauteur de l'œil, pour l'herbe dont l'anneau se compte à vol d'oiseau.
        void Semer(Camera camera, Vector3 oeil, float dessus, (float pas, Vector4 anneau)[] anneaux, Material materiau, Mesh touffe, float CARREAU)
        {
            foreach (var (pas, anneau) in anneaux)
            {
                int cote = Mathf.RoundToInt(CARREAU / pas), n = Mathf.CeilToInt(anneau.w / CARREAU);
                float vrai = cote * pas; // le côté d'un carreau, multiple du pas : la grille ne bouge pas quand on avance
                int ci = Mathf.FloorToInt(oeil.x / vrai), cj = Mathf.FloorToInt(oeil.z / vrai);
                for (int j = -n; j <= n; j++)
                    for (int i = -n; i <= n; i++)
                    {
                        float x = (ci + i) * vrai, z = (cj + j) * vrai;
                        float dx = Mathf.Max(x - oeil.x, oeil.x - x - vrai, 0), dz = Mathf.Max(z - oeil.z, oeil.z - z - vrai, 0);
                        float fx = Mathf.Max(Mathf.Abs(x - oeil.x), Mathf.Abs(x + vrai - oeil.x)), fz = Mathf.Max(Mathf.Abs(z - oeil.z), Mathf.Abs(z + vrai - oeil.z));
                        if (dx * dx + dz * dz > anneau.w * anneau.w || fx * fx + fz * fz + dessus * dessus < anneau.x * Mathf.Abs(anneau.x)) continue;
                        float y0 = float.MaxValue, y1 = float.MinValue;
                        for (int q = 0; q < 9; q++) { float y = sol.Hauteur(x + q % 3 * vrai / 2, z + q / 3 * vrai / 2); y0 = Mathf.Min(y0, y); y1 = Mathf.Max(y1, y); }
                        var boite = new Bounds(new Vector3(x + vrai / 2, (y0 + y1) / 2 + 0.2f, z + vrai / 2), new Vector3(vrai + 1, y1 - y0 + 1.5f, vrai + 1));
                        if (!GeometryUtility.TestPlanesAABB(plans, boite)) continue;
                        bloc.SetVector(CARREAU_LU, new Vector4(x, z, pas, cote)); bloc.SetVector(ANNEAU, anneau);
                        Graphics.RenderMeshPrimitives(new RenderParams(materiau) { worldBounds = boite, matProps = bloc, camera = camera, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = true, layer = gameObject.layer }, touffe, 0, cote * cote);
                    }
            }
        }

        void OnDestroy()
        {
            RenderPipelineManager.beginCameraRendering -= Dessiner;
            foreach (var o in new Object[] { materiau, haute, touffe, croix }) if (o != null) Destroy(o);
        }
    }
}
