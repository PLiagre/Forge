using System.Collections.Generic;
using System.Runtime.InteropServices;
using Forge.Montagne;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Bataille
{
    // Les marques posées au sol pour cette image : qui les veut les redemande à chaque fois. Un rond, un trait, des tirets qui courent, la place d'une troupe, une flèche, un arc.
    public sealed class Marques : DessinSansObjet
    {
        [StructLayout(LayoutKind.Sequential)] struct Marque { public float4 forme, trace, couleur, leve; }
        const int CARRES = 16 * 4; const float LONGUEUR = 36; const float TRAIT = 0, TIRETS = 1, SURFACE = 2, POINTE = 3; // la longueur au plus d'un trait d'un seul tenant : au-delà, il ne suivrait plus le terrain
        static readonly int LISTE = Shader.PropertyToID("_Marques"), RONDE = Shader.PropertyToID("_MarqueRonde"), POINT = Shader.PropertyToID("_PointDEcran"), HEURE = Shader.PropertyToID("_HeureDesMarques");

        // Une sorte de marque : sa liste et son tampon, qui grandit quand il le faut.
        sealed class Sorte
        {
            public readonly List<Marque> liste = new List<Marque>(); GraphicsBuffer tampon; public MaterialPropertyBlock bloc;
            public void Envoyer() { if (liste.Count == 0) return; bloc ??= new MaterialPropertyBlock(); if (tampon == null || tampon.count < liste.Count) { tampon?.Dispose(); tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, math.ceilpow2(math.max(256, liste.Count)), Marshal.SizeOf<Marque>()); bloc.SetBuffer(LISTE, tampon); } tampon.SetData(liste); }
            public void Rendre() { tampon?.Dispose(); tampon = null; }
        }
        readonly Sorte ronds = new Sorte(), traits = new Sorte(); Material materiau;
        public int Ronds => ronds.liste.Count; public int Traits => traits.liste.Count;

        public void Preparer(Shader shader) { if (materiau != null) Destroy(materiau); materiau = Matiere(shader, "Marques"); }

        public void Effacer() { ronds.liste.Clear(); traits.liste.Clear(); }
        // À appeler quand tout est posé.
        public void Envoyer() { ronds.Envoyer(); traits.Envoyer(); }

        static float4 Teinte(Color c, float part) { c = c.linear; return new float4(c.r, c.g, c.b, c.a * part); }
        // `anneau` : un cercle ; sinon, une pastille. `leve` : ce qui le porte au-dessus du sol.
        public void Rond(float2 ou, float rayon, Color c, float part = 1, bool anneau = true, float leve = 0) => ronds.liste.Add(new Marque { forme = new float4(ou, rayon, anneau ? 1 : 0), couleur = Teinte(c, part), leve = new float4(leve, 0, 0, 0) });
        public void Trait(float2 a, float2 b, float demi, float points, Color c, float part = 1, bool tirets = false)
        {
            float loin = math.distance(a, b); if (loin < 0.01f) return; int n = math.max(1, (int)math.ceil(loin / LONGUEUR)); var teinte = Teinte(c, part);
            for (int i = 0; i < n; i++) traits.liste.Add(new Marque { forme = new float4(math.lerp(a, b, i / (float)n), math.lerp(a, b, (i + 1) / (float)n)), trace = new float4(demi, points, tirets ? TIRETS : TRAIT, loin * i / n), couleur = teinte });
        }
        // Un trait en l'air, d'une altitude à l'autre : la crête d'un mur.
        public void EnHaut(float2 a, float2 b, float ya, float yb, float demi, float points, Color c, float part) => traits.liste.Add(new Marque { forme = new float4(a, b), trace = new float4(demi, points, TRAIT, 0), couleur = Teinte(c, part), leve = new float4(ya, yb, 1, 0) });
        // Une flèche en tirets jusqu'à sa pointe.
        public void Fleche(float2 a, float2 b, Color c, float part, float demi = 0.26f, float points = 3.4f)
        {
            float loin = math.distance(a, b); if (loin < 1) return; float2 sens = (b - a) / loin; float tete = math.min(loin * 0.5f, math.max(3.2f, loin * 0.045f)); Trait(a, b - sens * tete, demi, points, c, part, true); traits.liste.Add(new Marque { forme = new float4(b - sens * tete, b), trace = new float4(tete * 0.42f, points * 3, POINTE, 0), couleur = Teinte(c, part) });
        }
        // La place d'une troupe : sa surface, plus vive devant, son front souligné et, au milieu, le sens où elle regarde.
        public void Place(float2 centre, float2 face, float front, float profondeur, Color c, float part = 1)
        {
            float2 droite = Rangs.Droite(face), demi = droite * (front / 2 + 0.7f); float fond = profondeur / 2 + 0.7f; float2 g = centre - demi, d = centre + demi; int n = math.max(1, (int)math.ceil(front / LONGUEUR)); var teinte = Teinte(c, part * 0.75f);
            // Le côté vif d'une surface est à droite de son trait : il va donc de la droite vers la gauche de la troupe.
            for (int i = 0; i < n; i++) traits.liste.Add(new Marque { forme = new float4(math.lerp(d, g, i / (float)n), math.lerp(d, g, (i + 1) / (float)n)), trace = new float4(fond, 2, SURFACE, 0), couleur = teinte });
            float2 devant = face * fond; Trait(g + devant, d + devant, 0.14f, 3, c, part); float coin = math.min(2.2f, fond); Trait(g + devant, g + devant - face * coin, 0.12f, 2.6f, c, part); Trait(d + devant, d + devant - face * coin, 0.12f, 2.6f, c, part);
            float pointe = math.clamp(front * 0.05f, 1.4f, 3.2f); traits.liste.Add(new Marque { forme = new float4(centre + devant + face * 0.25f, centre + devant + face * (0.25f + pointe)), trace = new float4(pointe * 0.62f, 7, POINTE, 0), couleur = Teinte(c, part) });
        }
        // Un arc de cercle devant une troupe, d'un angle à l'autre de part et d'autre de ce qu'elle regarde, en radians.
        public void Arc(float2 centre, float2 face, float rayon, float ouverture, Color c, float part)
        {
            float cap = math.atan2(face.x, face.y); int n = math.max(6, (int)(rayon * ouverture * 2 / 9)); float2 Sur(int i) { math.sincos(cap - ouverture + 2 * ouverture * i / n, out float s, out float o); return centre + rayon * new float2(s, o); }
            for (int i = 0; i < n; i++) Trait(Sur(i), Sur(i + 1), 0.14f, 2.4f, c, part);
        }

        protected override void Dessiner(Camera camera)
        {
            if (materiau == null || camera.cameraType != CameraType.Game && camera.cameraType != CameraType.SceneView) return; float point = 2 * math.tan(camera.fieldOfView * math.PI / 360) / math.max(1, camera.pixelHeight); Tracer(traits, 0, CARRES * 6); Tracer(ronds, 1, 6);
            void Tracer(Sorte s, float ronde, int sommets)
            {
                if (s.liste.Count == 0 || s.bloc == null) return; s.bloc.SetFloat(RONDE, ronde); s.bloc.SetFloat(POINT, point); s.bloc.SetFloat(HEURE, Time.unscaledTime); Graphics.RenderPrimitives(new RenderParams(materiau) { worldBounds = PARTOUT, matProps = s.bloc, camera = camera, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false, layer = gameObject.layer }, MeshTopology.Triangles, sommets, s.liste.Count);
            }
        }
        void OnDestroy() { ronds.Rendre(); traits.Rendre(); if (materiau != null) Destroy(materiau); }
    }
}
