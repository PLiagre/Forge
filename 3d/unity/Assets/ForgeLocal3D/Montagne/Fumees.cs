using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Ce qui brûle dans la ville : la fumée des cheminées, la flamme des torches et la lueur qu'elle jette. Un appel de dessin pour
    // toutes les cheminées, un pour toutes les torches ; leur mouvement est au shader.
    public sealed class Fumees : MonoBehaviour
    {
        const int BOUFFEES = 24, SOMMETS = 6;
        static readonly int FOYERS = Shader.PropertyToID("_Foyers"), NOMBRE = Shader.PropertyToID("_Bouffees"), PART = Shader.PropertyToID("_PartQuiFume");

        internal sealed class Feux : IDisposable
        {
            public GraphicsBuffer foyers; public Material materiau; public MaterialPropertyBlock bloc; public Bounds bornes; public int nombre;
            public void Dispose() { foyers?.Dispose(); if (materiau != null) Destroy(materiau); }
        }
        Feux cheminees, torches; readonly List<Light> lueurs = new List<Light>();

        // La part des cheminées qui fument ce jour-là, et l'éclat des torches, de 0 à 1.
        public float Fument { get; set; } = 1;
        public float Brulent { get; set; } = 1;
        public int NombreDeFoyers => cheminees?.nombre ?? 0;
        public int NombreDeTorches => torches?.nombre ?? 0;

        public void Poser(ReglagesDeMontagne reglages, IReadOnlyList<Vector3> conduits, IReadOnlyList<Vector3> flammes)
        {
            Vider(); if (reglages.shaderFumee == null || reglages.shaderFlamme == null) throw new InvalidOperationException("ville de montagne sans fumée : refaire les réglages");
            cheminees = Faire(reglages.shaderFumee, conduits, 14); torches = Faire(reglages.shaderFlamme, flammes, 3);
            foreach (var p in flammes)
            {
                var go = new GameObject("Lueur"); go.transform.SetParent(transform, false); go.transform.position = p + Vector3.up * 0.25f;
                var l = go.AddComponent<Light>(); l.type = LightType.Point; l.color = new Color(1, 0.55f, 0.22f); l.range = 7.5f; l.shadows = LightShadows.None; l.renderMode = LightRenderMode.ForcePixel; lueurs.Add(l);
            }
        }

        internal static Feux Faire(Shader shader, IReadOnlyList<Vector3> ou, float marge, int parFoyer = BOUFFEES)
        {
            if (ou.Count == 0) return null;
            var f = new Feux { nombre = ou.Count, materiau = new Material(shader), bloc = new MaterialPropertyBlock() };
            var liste = new Vector4[ou.Count]; var b = new Bounds(ou[0], Vector3.zero);
            for (int i = 0; i < ou.Count; i++) { liste[i] = new Vector4(ou[i].x, ou[i].y, ou[i].z, Mathf.Repeat(ou[i].x * 0.317f + ou[i].z * 0.713f + ou[i].y * 0.171f, 1)); b.Encapsulate(ou[i]); }
            b.Expand(marge * 2); f.bornes = b; f.foyers = new GraphicsBuffer(GraphicsBuffer.Target.Structured, ou.Count, 16); f.foyers.SetData(liste);
            f.bloc.SetBuffer(FOYERS, f.foyers); f.bloc.SetFloat(NOMBRE, parFoyer);
            return f;
        }

        void Update()
        {
            Dessiner(cheminees, BOUFFEES, Fument, gameObject.layer); Dessiner(torches, 2, Brulent, gameObject.layer);
            for (int i = 0; i < lueurs.Count; i++)
            {
                float t = Time.time * 7 + i * 13; lueurs[i].enabled = Brulent > 0.02f; lueurs[i].intensity = Brulent * 2.6f * (0.88f + 0.12f * Mathf.Sin(t) * Mathf.Sin(t * 0.61f + 2));
            }
        }

        internal static void Dessiner(Feux f, int parFoyer, float part, int couche)
        {
            if (f == null || part <= 0.001f) return;
            f.bloc.SetFloat(PART, part);
            var p = new RenderParams(f.materiau) { worldBounds = f.bornes, matProps = f.bloc, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false, layer = couche };
            Graphics.RenderPrimitives(p, MeshTopology.Triangles, SOMMETS, f.nombre * parFoyer);
        }

        void Vider() { cheminees?.Dispose(); torches?.Dispose(); cheminees = torches = null; foreach (var l in lueurs) if (l != null) Destroy(l.gameObject); lueurs.Clear(); }
        void OnDestroy() => Vider();
    }
}
