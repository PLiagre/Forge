using UnityEngine;

namespace Forge.Pont {
    // La terre photographiée pour l'interface. Une caméra à part, qui ne s'allume jamais seule, ne voit que la couche du sol : la terre, ses
    // arbres et ses bourgs au jour de la carte, sans nom, ni figurine, ni marque (`SolDeCarte.COUCHE`). Elle regarde comme la carte de près, le nord
    // en haut, et se penche comme on le lui demande.
    public sealed class ChambreDeCarte : System.IDisposable {
        // Le champ de ses vues, de haut en bas : plus serré que celui de la carte, pour qu'une vue penchée ne montre jamais l'horizon.
        public const float CHAMP = 24f, PENTE_MAX = 65f;
        private static readonly float DEMI_CHAMP = Mathf.Tan(CHAMP * Mathf.Deg2Rad / 2f);
        private readonly CarteDessinee carte; private readonly Camera camera;

        public ChambreDeCarte(CarteDessinee carte) {
            this.carte = carte; camera = new GameObject("Chambre de la carte").AddComponent<Camera>(); camera.transform.SetParent(carte.transform, false); camera.enabled = false;
            camera.cullingMask = 1 << SolDeCarte.COUCHE; camera.clearFlags = CameraClearFlags.SolidColor; camera.fieldOfView = CHAMP; camera.allowHDR = false; camera.useOcclusionCulling = false;
        }
        public void Dispose() { if (camera == null) return; if (Application.isPlaying) Object.Destroy(camera.gameObject); else Object.DestroyImmediate(camera.gameObject); }

        // Rend dans cette image le sol autour de ce point (km locaux) : `demi` km de part et d'autre du point visé, de bas en haut de l'image si la vue
        // était droite, penchée de tant de degrés vers le nord. Faux si la carte n'est pas posée.
        public bool Photographier(RenderTexture image, Vector2 vise, float demi, float pente) {
            if (carte.Sol == null || camera == null || image == null) return false; pente = Mathf.Clamp(pente, 0f, PENTE_MAX);
            float b = pente * Mathf.Deg2Rad, distance = demi / DEMI_CHAMP; Vector3 regard = new Vector3(0f, -Mathf.Cos(b), Mathf.Sin(b)), haut = new Vector3(0f, Mathf.Sin(b), Mathf.Cos(b));
            // Le point visé est au sol, pas au niveau de la mer : une vue penchée sur un bourg de montagne garde ce bourg au milieu.
            Vector3 sol = carte.SurLeSol(vise.x, vise.y, 0f), place = sol - regard * distance;
            camera.nearClipPlane = Mathf.Max(0.01f, distance * 0.05f); camera.farClipPlane = distance * 8f; camera.backgroundColor = carte.camera != null ? carte.camera.backgroundColor : Color.black;
            camera.transform.SetPositionAndRotation(carte.transform.TransformPoint(place), carte.transform.rotation * Quaternion.LookRotation(regard, haut));
            camera.targetTexture = image; camera.Render(); camera.targetTexture = null; return true;
        }
    }
}
