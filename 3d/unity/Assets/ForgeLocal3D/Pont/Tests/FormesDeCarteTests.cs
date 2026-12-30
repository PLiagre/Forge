using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests {
    // Les petites formes de la carte, faites par le code : ses faces tournées vers le dehors, ses parts teintées marquées par l'alpha de leurs sommets ; et une forme ne descend
    // jamais sous sa taille minimale à l'écran.
    public sealed class FormesDeCarteTests {
        private static readonly Color PIERRE = new Color(0.9f, 0.86f, 0.78f), BOIS = new Color(0.18f, 0.15f, 0.12f), ACIER = new Color(0.5f, 0.52f, 0.55f), TOILE = new Color(0.85f, 0.8f, 0.7f);
        private readonly List<Object> crees = new List<Object>();
        [TearDown] public void Fermer() { foreach (Object o in crees) if (o != null) Object.DestroyImmediate(o); crees.Clear(); }
        private Mesh Garde(Mesh m) { crees.Add(m); return m; }

        // Le rayon d'un maillage autour de son axe, et ses faces : chaque triangle avec sa normale de sommet.
        private static float Rayon(Mesh m) => m.vertices.Max(p => new Vector2(p.x, p.z).magnitude);
        private static void FacesTourneesDehors(Mesh m, string nom) {
            Vector3[] p = m.vertices, n = m.normals; int[] t = m.triangles; Assert.AreEqual(p.Length, n.Length, nom + " : une normale par sommet"); Assert.AreEqual(p.Length, m.colors32.Length, nom + " : une couleur par sommet");
            Assert.Greater(t.Length, 0, nom + " : aucun triangle");
            for (int k = 0; k < t.Length; k += 3) {
                Vector3 face = Vector3.Cross(p[t[k + 1]] - p[t[k]], p[t[k + 2]] - p[t[k]]);
                Assert.Greater(face.magnitude, 1e-6f, nom + " : un triangle plat");
                // Unity voit de face un triangle dont la normale est celle de ce produit : elle doit être celle de ses sommets.
                Assert.Greater(Vector3.Dot(face.normalized, n[t[k]]), 0.99f, nom + " : un triangle tourne le dos à sa normale");
                Assert.AreEqual(1f, n[t[k]].magnitude, 1e-3f, nom + " : une normale qui n'est pas de longueur 1");
            }
        }

        [Test] public void Une_figurine_ne_descend_pas_sous_sa_taille_a_l_ecran() {
            Camera camera = new GameObject("Caméra témoin").AddComponent<Camera>(); crees.Add(camera.gameObject); // détruite avant l'écran qu'elle vise
            var ecran = new RenderTexture(1600, 900, 16); crees.Add(ecran); camera.targetTexture = ecran; camera.fieldOfView = 30f; camera.nearClipPlane = 1f; camera.farClipPlane = 20000f;
            camera.transform.SetPositionAndRotation(new Vector3(0f, 0f, -1000f), Quaternion.identity);
            const float RAYON = 4f, MIN = 24f; float demiChamp = Mathf.Tan(15f * Mathf.Deg2Rad);
            // À 1 000 km : un pixel couvre 2 × 1 000 × tan(15°) / 900 km ; la figurine de 8 km en ferait 13, elle est grossie jusqu'à 24.
            float kmParPixel = 2f * 1000f * demiChamp / 900f; Assert.AreEqual(kmParPixel, FormesDeCarte.KmParPixel(camera, Vector3.zero), 1e-4f);
            float echelle = FormesDeCarte.EchellePourLEcran(camera, Vector3.zero, RAYON, MIN);
            Assert.Greater(echelle, 1.5f, "échantillon vide : la figurine est déjà assez grande"); Assert.AreEqual(MIN, 2f * RAYON * echelle / kmParPixel, 1e-2f, "la figurine grossie n'a pas sa taille minimale à l'écran");
            // De près elle garde sa taille : 100 km devant la caméra, elle fait déjà plus de 24 pixels.
            Assert.AreEqual(1f, FormesDeCarte.EchellePourLEcran(camera, new Vector3(0f, 0f, -900f), RAYON, MIN), "une figurine assez grande est grossie");
            // Derrière la caméra, ni grossie ni mesurée.
            Assert.AreEqual(1f, FormesDeCarte.EchellePourLEcran(camera, new Vector3(0f, 0f, -2000f), RAYON, MIN)); Assert.AreEqual(0f, FormesDeCarte.KmParPixel(camera, new Vector3(0f, 0f, -2000f)));
            // Sous une caméra à plat, la même règle.
            camera.orthographic = true; camera.orthographicSize = 450f; Assert.AreEqual(1f, FormesDeCarte.KmParPixel(camera, Vector3.zero), 1e-5f); Assert.AreEqual(3f, FormesDeCarte.EchellePourLEcran(camera, Vector3.zero, RAYON, MIN), 1e-4f);
        }

        // Lu une fois par image, le regard dit de chaque point la même place que la caméra, penchée ou à plat, dans un cadre qui ne prend pas tout l'écran et sur une racine posée de travers.
        [Test] public void Le_regard_dit_les_memes_places_que_la_camera() {
            Camera camera = new GameObject("Caméra témoin").AddComponent<Camera>(); crees.Add(camera.gameObject); var ecran = new RenderTexture(1600, 900, 16); crees.Add(ecran); camera.targetTexture = ecran;
            camera.rect = new Rect(0.1f, 0.2f, 0.7f, 0.6f); camera.fieldOfView = 30f; camera.nearClipPlane = 1f; camera.farClipPlane = 20000f; camera.transform.SetPositionAndRotation(new Vector3(20f, 900f, -400f), Quaternion.Euler(60f, 12f, 0f));
            Transform racine = new GameObject("Racine témoin").transform; crees.Add(racine.gameObject); racine.SetPositionAndRotation(new Vector3(30f, -12f, 45f), Quaternion.Euler(10f, 35f, -5f)); racine.localScale = Vector3.one * 1.5f; int devant = 0, derriere = 0;
            foreach (bool plate in new[] { false, true }) {
                camera.orthographic = plate; camera.orthographicSize = 300f; Regard regard = new Regard(camera, racine), duMonde = new Regard(camera, null); Assert.AreEqual(camera.pixelRect, regard.Ecran); Assert.AreEqual(camera.pixelHeight, regard.Hauteur);
                for (float x = -900f; x <= 900f; x += 300f) for (float y = -50f; y <= 1450f; y += 500f) for (float z = -900f; z <= 900f; z += 300f) {
                    var p = new Vector3(x, y, z); Vector3 monde = racine.TransformPoint(p), attendue = camera.WorldToScreenPoint(monde), lue = regard.Place(p); Assert.AreEqual(attendue.z, lue.z, 1e-2f, "la profondeur de " + p);
                    Assert.AreEqual(FormesDeCarte.KmParPixel(camera, monde), regard.KmParPixel(p), 1e-4f, "les km d'un pixel en " + p); if (attendue.z <= camera.nearClipPlane) { derriere++; continue; }
                    devant++; float jeu = 0.02f + 1e-4f * ((Vector2)attendue).magnitude; Assert.Less(((Vector2)(attendue - lue)).magnitude, jeu, "la place de " + p); Assert.Less(((Vector2)(attendue - duMonde.Place(monde))).magnitude, jeu, "la place dans le monde de " + p);
                }
            }
            Assert.Greater(devant, 100, "échantillon vide : rien devant la caméra"); Assert.Greater(derriere, 20, "échantillon vide : rien derrière elle");
        }

        [Test] public void Le_materiau_d_une_figurine_porte_sa_teinte() {
            var teinte = new Color(0.6f, 0.2f, 0.4f, 0.3f); Material m = FormesDeCarte.Matiere(teinte); crees.Add(m);
            Assert.AreEqual(FormesDeCarte.SHADER, m.shader.name, "le matériau n'est pas celui des figurines"); Assert.AreEqual((Color32)new Color(0.6f, 0.2f, 0.4f, 1f), (Color32)m.color, "la teinte du matériau, opaque");
            // Les figurines passent devant les noms des pays, imprimés sur le terrain.
            Assert.Greater(m.shader.renderQueue, Resources.Load<Shader>("Forge/NomDeCarte").renderQueue, "une figurine se dessine avant les noms des pays");
        }
    }
}
