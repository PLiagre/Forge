using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Forge.Montagne
{
    // Les gens d'une ville, dessinés tous ensemble avec ce qu'ils tiennent : un appel par corps ou par objet et par niveau de détail, quel
    // que soit leur nombre. Elle ne sait ni qui ils sont ni où ils vont : on lui donne, à chaque image, leur place, leur geste, leurs
    // teintes et leur charge.
    public sealed class FouleDeMontagne : MonoBehaviour
    {
        // Un passant tel que `Gens.shader` le lit.
        [StructLayout(LayoutKind.Sequential)]
        public struct Passant
        {
            public Vector4 place;     // où il est ; son cap, en radians
            public Vector4 geste;     // deux images voisines, la part de la seconde ; sa taille, 1 pour celle du corps
            public Vector4 avant;     // le geste qu'il quitte, de même ; la part du nouveau, 1 s'il ne quitte rien
            public Vector4 chaperon;  // sa teinte ; la boue qu'il porte
            public Vector4 robe;      // sa teinte ; sa maigreur
            public Vector4 chausses;  // leur teinte ; un hasard à lui
            public Vector4 cheveux;   // leur teinte ; sa présence, de 0 à 1 : il s'efface en passant une porte. Le shader y lit le fondu entre deux niveaux
        }
        // Un passant à montrer, et le rang de ce qu'il tient dans `Charges` ; −1, les mains vides.
        public struct Montre { public Passant passant; public int charge; }

        public const float ETOFFE_NEUTRE = 0.214f, CHEVEUX_DU_CORPS = 0.045f; // la luminance que portent les images : une teinte s'y rapporte
        static readonly float[] SEUILS = { 0.20f, 0.055f, 0.0035f }; const float FONDU = 0.14f; // la part de la hauteur de l'écran où chaque niveau commence
        const float OMBRE = 90, MARGE_D_OMBRE = 14, OBJET = 0.013f; // sous cette part de l'écran, on ne voit plus ce que quelqu'un tient
        static readonly int PASSANTS = Shader.PropertyToID("_Passants"), PREMIER = Shader.PropertyToID("_Premier"), PRISE = Shader.PropertyToID("_Prise"), OS = Shader.PropertyToID("_Os");

        // Un objet qu'un corps tient : ses maillages, sa prise, et ses porteurs à cette image, par niveau.
        sealed class Objet { public Mesh[] mailles; public int os; public Vector4[] prise; public readonly List<Passant>[] niveaux = { new List<Passant>(), new List<Passant>(), new List<Passant>() }; }
        sealed class Troupe
        {
            public CorpsDeMontagne corps; public Material materiau, objets; public readonly List<Montre> gens = new List<Montre>(); public readonly List<Passant>[] niveaux = { new List<Passant>(), new List<Passant>(), new List<Passant>(), new List<Passant>() };
            public List<Objet>[] charges;
        }
        readonly List<Troupe> troupes = new List<Troupe>(); readonly List<Passant> ranges = new List<Passant>(); readonly Plane[] plans = new Plane[6]; GraphicsBuffer tampon; MaterialPropertyBlock bloc; bool abonnee;

        public int Vus { get; private set; }       // ceux que la dernière image a dessinés
        public IReadOnlyList<Montre> Gens(int corps) => troupes[corps].gens;
        public IReadOnlyList<string> Charges => charges; readonly List<string> charges = new List<string>(); // ce qu'on peut leur faire tenir
        public int Charge(string nom) { int k = charges.IndexOf(nom); return k >= 0 ? k : throw new ArgumentException("rien de ce nom ne se tient : " + nom, nameof(nom)); }

        // `ville` : celle dont le kit donne les objets. Sans elle, ils ont tous les mains vides.
        public void Preparer(Shader gens, Shader accessoires, IReadOnlyList<CorpsDeMontagne> corps, VilleDeMontagne ville)
        {
            if (gens == null || accessoires == null || corps == null || corps.Count == 0) throw new InvalidOperationException("une foule sans shader ou sans corps : refaire les réglages");
            Vider(); foreach (var c in corps) if (c == null || c.niveaux.Length != CorpsDeMontagne.NIVEAUX) throw new InvalidOperationException("un corps manque à la foule"); else foreach (var p in c.prises) if (!charges.Contains(p.nom)) charges.Add(p.nom);
            foreach (var c in corps)
            {
                var m = new Material(gens) { name = "Gens " + c.id }; c.Remplir(m); var t = new Troupe { corps = c, materiau = m, charges = new List<Objet>[charges.Count] }; for (int k = 0; k < charges.Count; k++) t.charges[k] = new List<Objet>(); troupes.Add(t); if (ville == null) continue;
                t.objets = new Material(accessoires) { name = "Ce que tient " + c.id }; ville.Kit.Matieres.Remplir(t.objets, "_BatiCouches"); t.objets.SetTexture("_Gestes", c.gestes); t.objets.SetFloat("_RangDesCouleurs", ville.Kit.Matieres.Indice("couleurs"));
                foreach (var p in c.prises) t.charges[charges.IndexOf(p.nom)].Add(new Objet { mailles = ville.MaillagesDUnObjet(p.piece, 3), os = p.os, prise = new[] { p.a, p.b, p.c } });
            }
            bloc = new MaterialPropertyBlock(); if (!abonnee) { RenderPipelineManager.beginCameraRendering += Dessiner; abonnee = true; }
        }

        public void Montrer(int corps, IEnumerable<Montre> gens) { var t = troupes[corps]; t.gens.Clear(); t.gens.AddRange(gens); }

        // Le geste d'un passant à l'instant `temps` : ses deux images voisines, et la part de la seconde.
        public static Vector4 Image(CorpsDeMontagne.Geste g, float temps, float taille)
        {
            float f = Mathf.Repeat(temps * g.cadence, g.images); int a = Mathf.Min((int)f, g.images - 1); return new Vector4(g.debut + a, g.debut + (a + 1) % g.images, f - a, taille);
        }
        // Une teinte d'écran, telle que le shader la multiplie à une étoffe neutre.
        public static Vector4 Teinte(Color c, float w = 0, float moyenne = ETOFFE_NEUTRE) { var l = c.linear; return new Vector4(l.r / moyenne, l.g / moyenne, l.b / moyenne, w); }

        void Dessiner(ScriptableRenderContext _, Camera camera)
        {
            if (!isActiveAndEnabled || camera.cameraType == CameraType.Preview || camera.cameraType == CameraType.Reflection) return;
            GeometryUtility.CalculateFrustumPlanes(camera, plans); Vector3 oeil = camera.transform.position; float ouvert = 2 * Mathf.Tan(camera.fieldOfView * Mathf.Deg2Rad / 2), portee = GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset u ? Mathf.Min(OMBRE, u.shadowDistance) : OMBRE;
            ranges.Clear(); Vus = 0;
            foreach (var t in troupes)
            {
                foreach (var n in t.niveaux) n.Clear(); foreach (var c in t.charges) foreach (var o in c) foreach (var n in o.niveaux) n.Clear();
                foreach (var montre in t.gens)
                {
                    var p = montre.passant; float la = p.cheveux.w; if (la <= 0.002f) continue;
                    float h = t.corps.taille * p.geste.w; var milieu = new Vector3(p.place.x, p.place.y + h / 2, p.place.z); float d = Mathf.Max(0.3f, Vector3.Distance(oeil, milieu)), part = h / (d * ouvert);
                    if (part < SEUILS[2]) continue; float dehors = float.MaxValue; for (int i = 0; i < 6; i++) dehors = Mathf.Min(dehors, plans[i].GetDistanceToPoint(milieu));
                    // Hors de l'image, il y porte encore son ombre.
                    if (dehors < -h * 0.7f) { if (d < portee && dehors > -MARGE_D_OMBRE) t.niveaux[3].Add(Fondre(p, 1)); continue; }
                    Vus++; int k = part > SEUILS[0] ? 0 : part > SEUILS[1] ? 1 : 2; float bas = k < 2 ? SEUILS[k] : 0, monte = k < 2 && la >= 1 ? Mathf.InverseLerp(bas, bas * (1 + FONDU), part) : 1;
                    if (monte >= 1) t.niveaux[k].Add(Fondre(p, la)); else { monte = Mathf.Max(0.001f, monte); t.niveaux[k].Add(Fondre(p, monte)); t.niveaux[k + 1].Add(Fondre(p, -monte)); }
                    if (montre.charge >= 0 && part > OBJET) foreach (var o in t.charges[montre.charge]) o.niveaux[k].Add(Fondre(p, Mathf.Min(la, Mathf.InverseLerp(OBJET, OBJET * 1.5f, part) + 0.003f)));
                }
                foreach (var n in t.niveaux) ranges.AddRange(n); foreach (var c in t.charges) foreach (var o in c) foreach (var n in o.niveaux) ranges.AddRange(n);
            }
            if (ranges.Count == 0) return;
            if (tampon == null || tampon.count < ranges.Count) { tampon?.Dispose(); tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, Mathf.Max(256, ranges.Count * 3 / 2), Marshal.SizeOf<Passant>()); }
            tampon.SetData(ranges); int premier = 0; boite = new Bounds(oeil, Vector3.one * 2000);
            foreach (var t in troupes)
            {
                for (int k = 0; k < 4; k++) if (t.niveaux[k].Count > 0) Appeler(camera, t.materiau, t.corps.niveaux[Mathf.Min(k, 2)], t.niveaux[k].Count, ref premier, k == 3 ? ShadowCastingMode.ShadowsOnly : ShadowCastingMode.On, null);
                foreach (var c in t.charges) foreach (var o in c) for (int k = 0; k < 3; k++) if (o.niveaux[k].Count > 0) Appeler(camera, t.objets, o.mailles[k], o.niveaux[k].Count, ref premier, k == 2 ? ShadowCastingMode.Off : ShadowCastingMode.On, o);
            }
        }
        Bounds boite;
        void Appeler(Camera camera, Material materiau, Mesh maillage, int nombre, ref int premier, ShadowCastingMode ombre, Objet objet)
        {
            bloc.Clear(); bloc.SetBuffer(PASSANTS, tampon); bloc.SetInteger(PREMIER, premier); premier += nombre; if (objet != null) { bloc.SetInteger(OS, objet.os); bloc.SetVectorArray(PRISE, objet.prise); }
            Graphics.RenderMeshPrimitives(new RenderParams(materiau) { worldBounds = boite, matProps = bloc, camera = camera, receiveShadows = true, layer = gameObject.layer, shadowCastingMode = ombre }, maillage, 0, nombre);
        }
        static Passant Fondre(Passant p, float f) { p.cheveux.w = f; return p; }

        void Vider()
        {
            foreach (var t in troupes) { if (t.materiau != null) Destroy(t.materiau); if (t.objets != null) Destroy(t.objets); } troupes.Clear(); charges.Clear(); tampon?.Dispose(); tampon = null;
        }
        void OnDestroy() { if (abonnee) RenderPipelineManager.beginCameraRendering -= Dessiner; abonnee = false; Vider(); }
    }
}
