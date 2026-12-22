using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // L'herbe autour de la caméra, en trois anneaux de moins en moins serrés. Chaque anneau est fait de carreaux calés sur le
    // monde ; on ne dessine que ceux que la caméra voit. Où l'herbe pousse, le shader le lit dans les masques du sol.
    public sealed class Herbe : MonoBehaviour
    {
        const float CARREAU = 9.6f;
        // Le pas entre deux touffes, et l'anneau qu'elles couvrent : naissance, pleine taille, déclin, fin.
        static readonly (float pas, Vector4 anneau)[] ANNEAUX =
        {
            (0.2f, new Vector4(-2, -1, 14, 20)), (0.32f, new Vector4(13, 19, 34, 44)), (0.6f, new Vector4(32, 43, 76, 96)),
        };
        static readonly int CARREAU_LU = Shader.PropertyToID("_Carreau"), ANNEAU = Shader.PropertyToID("_Anneau");

        Material materiau; Mesh touffe; MaterialPropertyBlock bloc; SolDeMontagne sol;
        readonly Plane[] plans = new Plane[6];

        public void Preparer(ReglagesDeMontagne reglages, SolDeMontagne sol)
        {
            this.sol = sol;
            materiau = new Material(reglages.shaderHerbe) { name = "Herbe" };
            touffe = Tresser(); bloc = new MaterialPropertyBlock();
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

        void Dessiner(ScriptableRenderContext _, Camera camera)
        {
            if (!isActiveAndEnabled || sol == null || sol.Largeur <= 0 || camera.cameraType == CameraType.Preview || camera.cameraType == CameraType.Reflection) return;
            Vector3 oeil = camera.transform.position; float portee = ANNEAUX[ANNEAUX.Length - 1].anneau.w;
            if (oeil.y - sol.Hauteur(oeil.x, oeil.z) > portee) return;
            GeometryUtility.CalculateFrustumPlanes(camera, plans);
            foreach (var (pas, anneau) in ANNEAUX)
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
                        if (dx * dx + dz * dz > anneau.w * anneau.w || fx * fx + fz * fz < anneau.x * Mathf.Abs(anneau.x)) continue;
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
            if (materiau != null) Destroy(materiau);
            if (touffe != null) Destroy(touffe);
        }
    }
}
