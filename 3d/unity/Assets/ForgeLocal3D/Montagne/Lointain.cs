using System;
using System.Collections.Generic;
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Les montagnes autour du site : le vrai relief sur cinquante kilomètres. Des carrés emboîtés partent du bord du site et
    // s'élargissent à pas constant : vue de la ville, la maille a partout la même finesse à l'écran. Le premier carré est le
    // bord du site lui-même, donc rien ne bâille entre les deux.
    public sealed class Lointain : MonoBehaviour
    {
        public const float DEMI = 25600;              // la moitié du côté de l'image des hauteurs, en mètres
        const int PAR_COTE = 400, SECTEURS = 16;      // points sur un côté du carré ; morceaux que la caméra voit ou non
        const float PAS = 1.0088f, FONDU = 1.09f;     // d'un carré au suivant ; où le bord du site a fini de se fondre

        const float DEMI_DU_BOIS = 4096; const int COTE_DU_BOIS = 512; // les bois qu'on connaît arbre par arbre : une case tous les 16 m

        static readonly int HAUTEURS = Shader.PropertyToID("_LoinHauteur"), CADRE = Shader.PropertyToID("_LoinCadre"), BOIS = Shader.PropertyToID("_LoinBois");
        Material materiau; Texture2D image, planDuBois; NativeArray<ushort> lues; byte[] bois; int n; float demi; Func<float, float, float> bord;
        readonly List<Mesh> maillages = new List<Mesh>();

        public void Preparer(ReglagesDeMontagne reglages)
        {
            image = reglages.lointain; n = image.width;
            if (image.format != TextureFormat.R16 || !image.isReadable) throw new InvalidOperationException("relief lointain : une image de seize bits lisible attendue, reçu " + image.format);
            lues = image.GetPixelData<ushort>(0);
            materiau = new Material(reglages.shaderLointain) { name = "Lointain" };
            materiau.SetTexture(HAUTEURS, image); materiau.SetVector(CADRE, new Vector4(-DEMI, -DEMI, 0.5f / DEMI, n));
        }

        // L'altitude du vrai relief, en mètres.
        public float Hauteur(float x, float z) => Lire(lues, n, new float2(x, z));
        // L'image `h` des hauteurs, de `n` points de côté, lue en un point du monde.
        public static float Lire(NativeArray<ushort> h, int n, float2 p)
        {
            float2 g = math.clamp((p / DEMI * 0.5f + 0.5f) * n - 0.5f, 0, n - 1.001f), f = math.frac(g); int2 i = (int2)math.floor(g); int k = i.y * n + i.x;
            return math.lerp(math.lerp(h[k], h[k + 1], f.x), math.lerp(h[k + n], h[k + n + 1], f.x), f.y) / 16f;
        }

        // La hauteur de ce que `Poser` a dressé : elle rejoint celle du site à son bord.
        public float Sol(float x, float z)
        {
            float k = math.max(math.abs(x), math.abs(z)) / demi; if (k >= FONDU) return Hauteur(x, z);
            return math.lerp(bord(x / math.max(k, 1), z / math.max(k, 1)), Hauteur(x, z), math.smoothstep(1, FONDU, k));
        }

        // La part de bois, de 0 à 1 : celle du site dedans, celle que la pente et l'altitude laissent dehors.
        public float Bois(float x, float z)
        {
            int i = (int)((x / DEMI_DU_BOIS * 0.5f + 0.5f) * COTE_DU_BOIS), j = (int)((z / DEMI_DU_BOIS * 0.5f + 0.5f) * COTE_DU_BOIS);
            return i < 0 || j < 0 || i >= COTE_DU_BOIS || j >= COTE_DU_BOIS ? 0 : bois[j * COTE_DU_BOIS + i] / 255f;
        }

        void Boiser(Func<float, float, float> couvert)
        {
            const int c = COTE_DU_BOIS; bois = new byte[c * c]; float pas = 2 * DEMI_DU_BOIS / c;
            for (int j = 0; j < c; j++)
                for (int i = 0; i < c; i++)
                {
                    float2 p = (new float2(i, j) + 0.5f) * pas - DEMI_DU_BOIS; float b;
                    if (math.cmax(math.abs(p)) < demi - 30) b = couvert(p.x, p.y);
                    else
                    {
                        float h = Hauteur(p.x, p.y), pente = math.length(new float2(Hauteur(p.x + 25, p.y) - Hauteur(p.x - 25, p.y), Hauteur(p.x, p.y + 25) - Hauteur(p.x, p.y - 25))) / 50;
                        b = math.smoothstep(-0.2f, 0.5f, 0.6f * noise.snoise(p * 0.0021f) + 0.4f * noise.snoise(p * 0.0075f) + 2.2f * (pente - 0.16f) + 0.004f * (h - 330)) * math.smoothstep(1.15f, 0.8f, pente) * math.smoothstep(1650, 1450, h);
                    }
                    bois[j * c + i] = (byte)(math.saturate(b) * 255);
                }
            if (planDuBois == null) planDuBois = new Texture2D(c, c, TextureFormat.R8, true, true) { name = "Bois du lointain", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Trilinear };
            planDuBois.SetPixelData(bois, 0); planDuBois.Apply(true, false);
            materiau.SetTexture(BOIS, planDuBois); materiau.SetFloat("_LoinBoisDemi", DEMI_DU_BOIS);
        }

        // `bord` : la hauteur du site en un point de son bord. `demi` : la moitié de son côté. `couvert` : le bois du site.
        public void Poser(float demi, Func<float, float, float> bord, Func<float, float, float> couvert)
        {
            this.demi = demi; this.bord = bord; Boiser(couvert);
            foreach (var m in maillages) Destroy(m); maillages.Clear();
            for (int k = transform.childCount - 1; k >= 0; k--) Destroy(transform.GetChild(k).gameObject);
            int tour = PAR_COTE * 4, carres = (int)math.ceil(math.log(DEMI * 0.995f / demi) / math.log(PAS)), large = tour / SECTEURS + 1;
            var bords = new NativeArray<float3>(tour + 1, Allocator.TempJob);
            for (int k = 0; k <= tour; k++)
            {
                float t = (k % PAR_COTE) / (float)PAR_COTE * 2 - 1; int c = k / PAR_COTE % 4;
                float2 p = demi * (c == 0 ? new float2(t, -1) : c == 1 ? new float2(1, t) : c == 2 ? new float2(-t, 1) : new float2(-1, -t));
                bords[k] = new float3(p.x, bord(p.x, p.y), p.y);
            }
            for (int s = 0; s < SECTEURS; s++)
            {
                var points = new NativeArray<Vector3>(large * (carres + 1), Allocator.TempJob);
                new Etendre { h = lues, n = n, bords = bords, debut = s * (large - 1), large = large, points = points }.Schedule(carres + 1, 8).Complete();
                var triangles = new int[(large - 1) * carres * 6]; int q = 0;
                for (int k = 0; k < carres; k++)
                    for (int i = 0; i + 1 < large; i++)
                    {
                        int a = k * large + i, b = a + 1, c = a + large, d = c + 1;
                        triangles[q++] = a; triangles[q++] = b; triangles[q++] = c; triangles[q++] = b; triangles[q++] = d; triangles[q++] = c;
                    }
                var m = new Mesh { name = "Lointain " + s, indexFormat = large * (carres + 1) > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
                m.SetVertices(points); m.SetTriangles(triangles, 0, true); m.UploadMeshData(true); points.Dispose(); maillages.Add(m);
                var go = new GameObject(m.name); go.transform.SetParent(transform, false); go.AddComponent<MeshFilter>().sharedMesh = m;
                var r = go.AddComponent<MeshRenderer>(); r.sharedMaterial = materiau; r.shadowCastingMode = ShadowCastingMode.Off; r.lightProbeUsage = LightProbeUsage.Off; r.receiveShadows = false;
            }
            bords.Dispose();
        }

        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Etendre : IJobParallelFor
        {
            [ReadOnly] public NativeArray<ushort> h; [ReadOnly] public NativeArray<float3> bords; public int n, debut, large;
            [NativeDisableParallelForRestriction] public NativeArray<Vector3> points;
            public void Execute(int carre)
            {
                float k = math.pow(PAS, carre), fond = math.smoothstep(1, FONDU, k);
                for (int i = 0; i < large; i++)
                {
                    float3 b = bords[debut + i]; float2 p = b.xz * k;
                    points[carre * large + i] = new Vector3(p.x, carre == 0 ? b.y : math.lerp(b.y, Lire(h, n, p), fond), p.y);
                }
            }
        }

        void OnDestroy()
        {
            foreach (var m in maillages) if (m != null) Destroy(m);
            if (materiau != null) Destroy(materiau);
            if (planDuBois != null) Destroy(planDuBois);
        }
    }
}
