using System.Collections.Generic;
using System.Runtime.InteropServices;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Bataille
{
    // Les enseignes : une par troupe, aux armes de son camp, que porte un homme du second rang. Il tombe, un autre la relève ; la troupe
    // se débande, l'enseigne reste à terre où elle l'a laissée. C'est à elles qu'on lit la bataille de loin.
    public sealed class Enseignes : DessinSansObjet
    {
        [StructLayout(LayoutKind.Sequential)] struct Enseigne { public float4 place, allure, sorte; } // le pied et le cap ; sa pente vers l'avant et vers la droite, sa chute, sa vitesse ; le rang des armes, sa forme, un hasard, sa lueur
        const int COLONNES = 18, LIGNES = 10; const float CHUTE_S = 1.3f;
        static readonly int LISTE = Shader.PropertyToID("_Enseignes"), ARMES = Shader.PropertyToID("_Armes"), POINT = Shader.PropertyToID("_PointDEcran");

        Material materiau; Mesh maillage; GraphicsBuffer tampon; Enseigne[] liste; float[] chutes; float2[] pieds, elans; bool[] posees; int nombre;

        public void Preparer(Shader shader, Texture2DArray armes, IReadOnlyList<TroupeDeBataille> troupes)
        {
            Rendre(); materiau = Matiere(shader, "Enseignes"); materiau.SetTexture(ARMES, armes); maillage = Coudre(); int n = troupes.Count; liste = new Enseigne[n]; chutes = new float[n]; pieds = new float2[n]; elans = new float2[n]; posees = new bool[n]; tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, math.max(1, n), Marshal.SizeOf<Enseigne>());
            for (int i = 0; i < n; i++) liste[i].sorte = new float4(troupes[i].Camp, troupes[i].Arme == ArmeDeTroupe.Cavaliers ? 1 : 0, HommesDeBataille.Tirage((uint)i + 7, 31), 0);
        }

        // Chacune suit son porteur, sans ses à-coups.
        public void Suivre(MiseEnScene scene, in Relief relief, Unity.Collections.NativeArray<float> lueurs, float duree)
        {
            var tous = scene.Hommes.Tous; nombre = liste.Length;
            for (int i = 0; i < nombre; i++)
            {
                var t = scene.Hommes.Troupes[i]; var vue = scene.Vues[i]; bool debout = t.debout > 0 && vue.attitude != Attitude.Deroute && vue.attitude != Attitude.Partie; ref var e = ref liste[i];
                chutes[i] = debout ? math.max(0, chutes[i] - duree / 0.9f) : math.min(1, chutes[i] + duree / CHUTE_S);
                if (debout)
                {
                    int place = t.debout > t.files + t.files / 2 ? t.files + t.files / 2 : math.min(t.debout - 1, t.files / 2); var h = tous[scene.Hommes.Homme(i, place)]; math.sincos(h.cap, out float s, out float c); float2 droite = new float2(c, -s), devant = new float2(s, c), voulu = h.ou + droite * (t.montee ? 0.55f : 0.36f) + devant * 0.12f;
                    float suite = posees[i] ? 1 - math.exp(-duree * 5) : 1; if (posees[i] && math.distance(voulu, pieds[i]) > 25) suite = 1; pieds[i] = math.lerp(pieds[i], voulu, suite); elans[i] = math.lerp(elans[i], h.elan, posees[i] ? 1 - math.exp(-duree * 2) : 1); e.place.w = posees[i] ? e.place.w + Tour(e.place.w, h.cap) * (1 - math.exp(-duree * 3)) : h.cap; posees[i] = true;
                    e.place.xyz = new float3(pieds[i].x, relief.Lire(pieds[i]).x + h.hauteur + (t.montee ? 0.55f : 0), pieds[i].y);
                }
                float vite = math.length(elans[i]); e.allure = new float4(math.min(0.2f, vite * 0.045f), 0, chutes[i] * chutes[i] * (3 - 2 * chutes[i]), vite); e.sorte.w = i < lueurs.Length ? lueurs[i] : 0;
            }
            if (nombre > 0) tampon.SetData(liste);
        }
        static float Tour(float de, float vers) { float d = vers - de; return d - 2 * math.PI * math.round(d / (2 * math.PI)); }

        // Où flotte l'enseigne de cette troupe : le haut de sa hampe.
        public Vector3 Haut(int troupe) => (Vector3)liste[troupe].place.xyz + Vector3.up * 4;

        protected override void Dessiner(Camera camera)
        {
            if (nombre == 0 || materiau == null) return; var bloc = new MaterialPropertyBlock(); bloc.SetBuffer(LISTE, tampon); bloc.SetFloat(POINT, 2 * math.tan(camera.fieldOfView * math.PI / 360) / math.max(1, camera.pixelHeight));
            Graphics.RenderMeshPrimitives(new RenderParams(materiau) { worldBounds = PARTOUT, matProps = bloc, camera = camera, receiveShadows = true, shadowCastingMode = ShadowCastingMode.On, layer = gameObject.layer }, maillage, 0, nombre);
        }

        // La hampe et son fer, puis l'étoffe : une grille que le shader fait battre. `uv.z` : 0 la hampe, 1 l'étoffe, 2 le fer.
        static Mesh Coudre()
        {
            var points = new List<Vector3>(); var normales = new List<Vector3>(); var uv = new List<Vector3>(); var t = new List<int>(); const int N = 6;
            void Anneaux(float y0, float r0, float y1, float r1, float matiere) { int d = points.Count; for (int k = 0; k <= N; k++) { float a = k * 2 * Mathf.PI / N; var n = new Vector3(Mathf.Cos(a), 0, Mathf.Sin(a)); points.Add(n * r0 + Vector3.up * y0); points.Add(n * r1 + Vector3.up * y1); normales.Add(n); normales.Add(n); uv.Add(new Vector3(k / (float)N, y0, matiere)); uv.Add(new Vector3(k / (float)N, y1, matiere)); if (k < N) { int s = d + k * 2; t.AddRange(new[] { s, s + 1, s + 2, s + 2, s + 1, s + 3 }); } } }
            Anneaux(-0.2f, 0.023f, 3.9f, 0.018f, 0); Anneaux(3.88f, 0.026f, 3.98f, 0.022f, 2); Anneaux(3.98f, 0.045f, 4.24f, 0.002f, 2);
            int premier = points.Count; for (int j = 0; j <= LIGNES; j++) for (int i = 0; i <= COLONNES; i++) { points.Add(Vector3.zero); normales.Add(Vector3.forward); uv.Add(new Vector3(i / (float)COLONNES, j / (float)LIGNES, 1)); if (i < COLONNES && j < LIGNES) { int s = premier + j * (COLONNES + 1) + i; t.AddRange(new[] { s, s + COLONNES + 1, s + 1, s + 1, s + COLONNES + 1, s + COLONNES + 2 }); } }
            var m = new Mesh { name = "Enseigne", hideFlags = HideFlags.DontSave }; m.SetVertices(points); m.SetNormals(normales); m.SetUVs(0, uv); m.SetTriangles(t, 0); m.bounds = PARTOUT; m.UploadMeshData(true); return m;
        }

        void Rendre() { nombre = 0; tampon?.Dispose(); tampon = null; if (materiau != null) Destroy(materiau); if (maillage != null) Destroy(maillage); }
        void OnDestroy() => Rendre();
    }
}
