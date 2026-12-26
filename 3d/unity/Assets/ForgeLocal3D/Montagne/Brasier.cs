using System;
using System.Collections.Generic;
using UnityEngine;

namespace Forge.Montagne
{
    // Un incendie : ses flammes, sa fumée noire, la lueur qu'il jette sur la rue. Il ne connaît que ses foyers et sa force ; quand il
    // prend, et quand il s'éteint, la cité le lui dit.
    public sealed class Brasier : IDisposable
    {
        const int CARRES = 14, BOUFFEES = 40; // par foyer : de feu, de fumée
        const float PORTEE = 24, ECLAT = 34;  // de ses lueurs, en mètres ; et leur force
        static readonly int PANACHE = Shader.PropertyToID("_Panache"), EPAIS = Shader.PropertyToID("_Epais"), CHUTE = Shader.PropertyToID("_Chute");
        static readonly Vector4 D_UN_FEU = new Vector4(30, 2.8f, 1, 1.1f), DES_CENDRES = new Vector4(2.5f, 0.55f, 0.2f, 0); // ce qu'ils ajoutent à la fumée d'une cheminée

        readonly Fumees.Feux flammes, fumee; readonly List<(Light lueur, float haut)> lueurs = new List<(Light, float)>(); readonly int couche; readonly float sol;

        // `sol` : l'altitude où tombent ses foyers quand la maison s'effondre.
        public Brasier(ReglagesDeMontagne reglages, Transform parent, IReadOnlyList<Vector3> foyers, IReadOnlyList<Vector3> panaches, IReadOnlyList<Vector3> eclats, float sol)
        {
            if (reglages.shaderFumee == null || reglages.shaderBrasier == null) throw new InvalidOperationException("ville de montagne sans feu : refaire les réglages");
            flammes = Fumees.Faire(reglages.shaderBrasier, foyers, 16, CARRES); fumee = Fumees.Faire(reglages.shaderFumee, panaches, 60, BOUFFEES); couche = parent.gameObject.layer; this.sol = sol;
            foreach (var p in eclats)
            {
                var go = new GameObject("Lueur d'incendie"); go.transform.SetParent(parent, false); go.transform.position = p;
                var l = go.AddComponent<Light>(); l.type = LightType.Point; l.color = new Color(1, 0.43f, 0.13f); l.range = PORTEE; l.shadows = LightShadows.None; l.renderMode = LightRenderMode.ForcePixel; lueurs.Add((l, p.y));
            }
        }

        // `force` : celle des flammes ; `epais` : ce qu'il reste de fumée ; `noire` : 1 au plus fort du feu, 0 sur des cendres ; `chute` : de
        // combien la maison est tombée. Tout va de 0 à 1.
        public void Dessiner(float force, float epais, float noire, float chute)
        {
            var tombe = new Vector4(sol, chute, 0, 0);
            if (force > 0.004f) { flammes.bloc.SetVector(CHUTE, tombe); Fumees.Dessiner(flammes, CARRES, force, couche); }
            if (epais > 0.004f) { fumee.bloc.SetVector(PANACHE, Vector4.Lerp(DES_CENDRES, D_UN_FEU, noire)); fumee.bloc.SetFloat(EPAIS, epais - 1); fumee.bloc.SetVector(CHUTE, tombe); Fumees.Dessiner(fumee, BOUFFEES, 1, couche); }
            for (int i = 0; i < lueurs.Count; i++)
            {
                var (l, haut) = lueurs[i]; float t = Time.time * 6 + i * 13; l.enabled = force > 0.02f; l.intensity = force * ECLAT * (0.82f + 0.18f * Mathf.Sin(t) * Mathf.Sin(t * 0.57f + 2));
                var p = l.transform.position; l.transform.position = new Vector3(p.x, Mathf.Lerp(haut, sol + 1.2f, chute), p.z);
            }
        }

        public void Dispose() { flammes?.Dispose(); fumee?.Dispose(); foreach (var (l, _) in lueurs) if (l != null) UnityEngine.Object.Destroy(l.gameObject); lueurs.Clear(); }
    }
}
