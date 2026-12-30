using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Bataille
{
    // Ce qui se dessine par milliers sans objet : chaque caméra qui rend l'appelle, et il lui donne ses appels de dessin.
    public abstract class DessinDeBataille : MonoBehaviour
    {
        protected virtual void OnEnable() => RenderPipelineManager.beginCameraRendering += Avant;
        protected virtual void OnDisable() => RenderPipelineManager.beginCameraRendering -= Avant;
        void Avant(ScriptableRenderContext _, Camera c) { if (c.cameraType != CameraType.Preview && c.cameraType != CameraType.Reflection) Dessiner(c); }
        protected abstract void Dessiner(Camera camera);

        protected static readonly Bounds PARTOUT = new Bounds(Vector3.zero, Vector3.one * 12000);
        // Un matériau que rien ne garde après elle, d'un shader qui doit être dans les réglages.
        protected static Material Matiere(Shader shader, string nom) => shader != null ? new Material(shader) { name = nom, hideFlags = HideFlags.DontSave } : throw new System.InvalidOperationException("« " + nom + " » sans shader : refaire les réglages de la bataille");
    }
}
