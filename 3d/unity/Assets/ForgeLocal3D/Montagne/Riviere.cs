using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // L'eau de la rivière : un ruban le long de son axe, plus large que son lit. Le terrain le borde : là où le sol est plus haut
    // que l'eau, le shader n'en montre rien.
    public sealed class Riviere : MonoBehaviour
    {
        const float DEBORD = 7, PAS = 4;
        Material materiau; Mesh ruban;

        // `axe` : x et z du monde en x et y, l'altitude de l'eau en z.
        public void Poser(ReglagesDeMontagne reglages, Vector3[] axe, float largeur)
        {
            Vider();
            var fil = new List<Vector3>(); float cours = 0; var points = new List<Vector3>(); var uv = new List<Vector2>(); var t = new List<int>();
            for (int i = 0; i + 1 < axe.Length; i++)
            {
                int n = Mathf.Max(1, Mathf.RoundToInt(Vector2.Distance(axe[i], axe[i + 1]) / PAS));
                for (int k = 0; k < n; k++) fil.Add(Vector3.Lerp(axe[i], axe[i + 1], k / (float)n));
            }
            fil.Add(axe[axe.Length - 1]);
            float demi = largeur / 2 + DEBORD;
            for (int i = 0; i < fil.Count; i++)
            {
                Vector2 d = ((Vector2)(fil[Mathf.Min(i + 1, fil.Count - 1)] - fil[Mathf.Max(i - 1, 0)])).normalized, c = new Vector2(-d.y, d.x);
                if (i > 0) cours += Vector2.Distance(fil[i], fil[i - 1]);
                for (int k = 0; k < 2; k++) { Vector2 q = (Vector2)fil[i] + c * (k == 0 ? -demi : demi); points.Add(new Vector3(q.x, fil[i].z, q.y)); uv.Add(new Vector2(k == 0 ? -demi : demi, cours)); }
                if (i > 0) { int s = i * 2; t.AddRange(new[] { s - 2, s, s - 1, s - 1, s, s + 1 }); }
            }
            ruban = new Mesh { name = "Rivière", indexFormat = IndexFormat.UInt32 }; ruban.SetVertices(points); ruban.SetUVs(0, uv); ruban.SetTriangles(t, 0, true); ruban.UploadMeshData(true);
            materiau = new Material(reglages.shaderEau) { name = "Eau vive" };
            gameObject.AddComponent<MeshFilter>().sharedMesh = ruban;
            var r = gameObject.AddComponent<MeshRenderer>(); r.sharedMaterial = materiau; r.shadowCastingMode = ShadowCastingMode.Off; r.lightProbeUsage = LightProbeUsage.Off;
        }

        void Vider()
        {
            if (ruban != null) Destroy(ruban);
            if (materiau != null) Destroy(materiau);
            foreach (var c in new Component[] { GetComponent<MeshRenderer>(), GetComponent<MeshFilter>() }) if (c != null) DestroyImmediate(c);
        }
        void OnDestroy() { if (ruban != null) Destroy(ruban); if (materiau != null) Destroy(materiau); }
    }
}
