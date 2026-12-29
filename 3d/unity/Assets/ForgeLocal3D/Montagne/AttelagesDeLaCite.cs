using System;
using System.Collections.Generic;
using System.Linq;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Les charrettes qui roulent, telles que la rue les montre : une caisse, deux roues, ce qu'elle porte, sa bête et la longe qui la mène, à
    // trois niveaux de détail. Où elles sont, ce qu'elles portent et comment marche la bête, `Charrette`, `Montage` et `PasDuCheval` le disent ; rien ici
    // n'en décide.
    public sealed class AttelagesDeLaCite : MonoBehaviour
    {
        // Une charrette à l'écran : celle qu'elle montre, le rang de son étape, et depuis quand elle paraît ou s'efface.
        sealed class Vue
        {
            public Charrette c; public int k, sien; public float depuis, presence = -1; public bool part; public Allant a;
            public GameObject objet; public Transform caisse, gauche, droite, bete, longe; public Transform[] os = new Transform[PasDuCheval.OS]; public Material matiere;
            public MeshFilter[] caisses, roues, charges, longes; public SkinnedMeshRenderer[] peaux; public string quoi; public int combien; public readonly Emprise[] places = new Emprise[PromeneurDeMontagne.MOMENTS];
        }

        static readonly float[] SEUILS = { 0.09f, 0.022f, 0.005f }; static readonly int PRESENCE = Shader.PropertyToID("_Presence");
        VilleDeMontagne ville; Transform racine; float3[] mains; List<Vue> vues = new List<Vue>(); readonly Stack<Vue> rangees = new Stack<Vue>(); readonly Os[] os = new Os[PasDuCheval.OS];
        readonly Dictionary<string, Mesh[]> maillages = new Dictionary<string, Mesh[]>(); readonly List<UnityEngine.Object> aDetruire = new List<UnityEngine.Object>();

        public int Dehors { get; private set; } // combien la rue en montre

        public void Preparer(VilleDeMontagne ville) { this.ville = ville; mains = ville.reglages.corps.Select(c => (float3)c.Trouver(PeupleDeLaCite.MENER).main).ToArray(); racine = new GameObject("Charrettes").transform; racine.SetParent(ville.transform, false); }

        // Celles dont la journée n'a pas changé la poursuivent ; les autres s'effacent d'où elles étaient et paraissent où elles sont.
        public void Accueillir(IReadOnlyList<Charrette> charrettes, float ici)
        {
            var avant = vues; vues = new List<Vue>(); foreach (var c in charrettes) { var v = avant.Find(x => !x.part && x.c.empreinte == c.empreinte); if (v != null) avant.Remove(v); else { v = rangees.Count > 0 ? rangees.Pop() : Dresser(); Atteler(v, c); v.depuis = ici; } v.c = c; vues.Add(v); }
            foreach (var v in avant) { if (!v.part) { v.part = true; v.depuis = ici; } vues.Add(v); }
        }

        // Une autre heure : chacune y retrouve où elle en est.
        public void Remettre() { foreach (var v in vues) v.k = v.sien = 0; }

        // Montre chacune où elle en est à cet instant du jour ; `ici` : l'horloge de l'écran, pour paraître et s'effacer.
        public void Montrer(float jour, float ici, Func<float2, float> altitude)
        {
            Dehors = 0; ville.Roulants.Clear();
            for (int i = vues.Count - 1; i >= 0; i--)
            {
                var v = vues[i]; float part = math.saturate((ici - v.depuis) / RuesDeLaCite.FONDU); if (v.part) part = 1 - part; if (v.part && part <= 0) { v.objet.SetActive(false); vues.RemoveAt(i); rangees.Push(v); continue; }
                v.a = v.c.Voir(jour, ref v.k); part *= v.a.presence; bool parait = v.a.dehors && part > 0.003f; if (v.objet.activeSelf != parait) v.objet.SetActive(parait); if (!parait) continue;
                if (v.presence != part) { v.presence = part; v.matiere.SetFloat(PRESENCE, part); } Poser(v, jour, altitude); Dehors++; if (!v.part) { v.c.Tenir(jour, v.k, v.places); ville.Roulants.Add(v.places); }
            }
        }

        void Poser(Vue v, float jour, Func<float2, float> altitude)
        {
            var a = v.a; var m = Montage.De(a, altitude); v.objet.transform.SetPositionAndRotation(m.ou, m.vers); v.caisse.SetPositionAndRotation(m.ou, m.caisse); v.gauche.SetPositionAndRotation(m.gauche, m.roueGauche); v.droite.SetPositionAndRotation(m.droite, m.roueDroite); v.bete.SetPositionAndRotation(m.bete.ou, m.vers);
            PasDuCheval.Poser(a.roule, a.foulee, a.allure, jour, m.bete, a.sens, altitude, os); for (int k = 0; k < os.Length; k++) v.os[k].SetLocalPositionAndRotation(os[k].ou, os[k].tourne);
            // Il la mène par la longe, et la lâche dès qu'elle s'arrête.
            var lui = PeupleDeLaCite.Voir(v.c.meneur, jour, ref v.sien); bool tient = lui.dehors && lui.geste == PeupleDeLaCite.MENER && lui.neuf > 0.9f; if (v.longe.gameObject.activeSelf != tient) v.longe.gameObject.SetActive(tient);
            if (tient) { var (mors, main) = m.Longe(os, lui, v.c.meneur.taille, mains[v.c.meneur.corps]); v.longe.SetPositionAndRotation(mors, Quaternion.LookRotation(main - mors)); v.longe.localScale = new Vector3(1, 1, math.distance(mors, main)); }
            if (v.quoi == a.charge && v.combien == a.nombre) return; v.quoi = a.charge; v.combien = a.nombre; var charge = a.charge == null || a.nombre == 0 ? null : Charge(a.charge, a.nombre); for (int k = 0; k < v.charges.Length; k++) v.charges[k].sharedMesh = charge?[k];
        }

        // Le meneur de celle que touche un rayon, à `portee` mètres au plus ; nul s'il n'en touche pas, ou si on la voit trop petite.
        // `portee` devient la distance où il la touche ; `pixel` : ce que couvre un pixel à un mètre.
        public Personne Viser(Ray rayon, ref float portee, float pixel)
        {
            const float HAUT = 1.75f; Personne vise = null;
            foreach (var v in vues)
            {
                if (v.part || !v.objet.activeSelf) continue; var t = v.objet.transform; float3 o = t.InverseTransformPoint(rayon.origin), d = t.InverseTransformDirection(rayon.direction), bas = new float3(-0.95f, 0, -3.8f), haut = new float3(0.95f, HAUT, Attelage.DERRIERE);
                float3 u = (bas - o) / d, w = (haut - o) / d; float entre = math.cmax(math.min(u, w)), sort = math.cmin(math.max(u, w)); if (sort < math.max(entre, 0) || entre > portee || HAUT < 12 * pixel * entre) continue; portee = entre; vise = v.c.meneur;
            }
            return vise;
        }

        // ---------- Ce dont elle est faite ----------

        Vue Dresser()
        {
            var v = new Vue { objet = new GameObject("Charrette"), matiere = new Material(ville.Bati) { name = "Bâti qui roule", enableInstancing = false } }; ville.Kit.Matieres.Remplir(v.matiere, "_BatiCouches"); v.matiere.EnableKeyword("_ROULE"); aDetruire.Add(v.matiere); v.objet.transform.SetParent(racine, false);
            const int N = KitDeMontagne.NIVEAUX; var niveaux = Enumerable.Range(0, N).Select(_ => new List<Renderer>()).ToArray();
            Transform Enfant(string nom, Transform de) { var t = new GameObject(nom).transform; t.SetParent(de, false); return t; }
            Renderer Regler(Renderer r, int k) { r.sharedMaterial = v.matiere; r.lightProbeUsage = LightProbeUsage.Off; niveaux[k].Add(r); return r; }
            MeshFilter[] Piece(Transform t) => Enumerable.Range(0, N).Select(k => { var e = Enfant("Niveau " + k, t).gameObject; var f = e.AddComponent<MeshFilter>(); Regler(e.AddComponent<MeshRenderer>(), k); return f; }).ToArray();
            v.caisse = Enfant("Caisse", v.objet.transform); v.gauche = Enfant("Roue gauche", v.objet.transform); v.droite = Enfant("Roue droite", v.objet.transform); v.bete = Enfant("Bête", v.objet.transform); v.longe = Enfant("Longe", v.objet.transform); v.longes = Piece(v.longe); v.caisses = Piece(v.caisse); v.charges = Piece(Enfant("Charge", v.caisse)); v.roues = Piece(v.gauche).Concat(Piece(v.droite)).ToArray();
            for (int k = 0; k < v.os.Length; k++) { v.os[k] = Enfant("Os " + k, v.bete); v.os[k].localPosition = PasDuCheval.Repos(k); }
            v.peaux = Enumerable.Range(0, N).Select(k => { var s = Enfant("Niveau " + k, v.bete).gameObject.AddComponent<SkinnedMeshRenderer>(); s.bones = v.os; s.rootBone = v.bete; s.quality = SkinQuality.Bone2; s.skinnedMotionVectors = false; s.localBounds = new Bounds(new Vector3(0, 0.9f, -0.2f), new Vector3(1.4f, 2.1f, 3.4f)); Regler(s, k); return s; }).ToArray();
            var groupe = v.objet.AddComponent<LODGroup>(); groupe.fadeMode = LODFadeMode.CrossFade; groupe.animateCrossFading = false; groupe.SetLODs(niveaux.Select((r, k) => new LOD(SEUILS[k], r.ToArray()) { fadeTransitionWidth = 0.12f }).ToArray()); groupe.localReferencePoint = new Vector3(0, 0.9f, -1.3f); groupe.size = 5.2f; v.objet.SetActive(false); return v;
        }

        // Celle-ci, ses bois à leur teinte et sa bête à sa robe.
        void Atteler(Vue v, Charrette c)
        {
            uint graine = math.hash(new uint2((uint)c.meneur.Cle, 7)); Mesh[] caisse = ville.MaillagesDUnObjet("attelage_caisse", graine), longe = ville.MaillagesDUnObjet("attelage_longe", graine); var roue = Maillages("attelage_roue", graine, Crotter); var peau = Maillages("attelage_cheval_" + c.robe, 1, Porter); const int N = KitDeMontagne.NIVEAUX;
            for (int k = 0; k < N; k++) { v.caisses[k].sharedMesh = caisse[k]; v.longes[k].sharedMesh = longe[k]; v.roues[k].sharedMesh = v.roues[N + k].sharedMesh = roue[k]; v.peaux[k].sharedMesh = peau[k]; v.charges[k].sharedMesh = null; } v.k = v.sien = 0; v.quoi = null; v.combien = 0; v.part = false;
        }

        Mesh[] Maillages(string piece, uint graine, Func<Mesh, Mesh> faire) { string cle = piece + " " + graine % 7; if (!maillages.TryGetValue(cle, out var m)) { maillages[cle] = m = ville.MaillagesDUnObjet(piece, graine).Select(faire).ToArray(); aDetruire.AddRange(m); } return m; }

        // Tant de charges d'homme, chacune à sa place dans la caisse.
        Mesh[] Charge(string quoi, int nombre)
        {
            string cle = quoi + " × " + nombre; if (maillages.TryGetValue(cle, out var m)) return m; var (piece, places) = Montage.CHARGES[quoi]; int rang = ville.Kit.Rang(piece);
            var poses = places.Take(nombre).Select((p, i) => new Pose { piece = rang, ou = p.xyz, angle = p.w, echelle = 1, glisse = new float2(0.37f, 0.21f) * i, mural = 1 }).ToList(); var teintes = CompositionDeMaison.TeinterUnObjet(ville.Kit.Matieres, 11);
            m = Enumerable.Range(0, KitDeMontagne.NIVEAUX).Select(k => Assemblage.Fondre(ville.Kit, poses, k, teintes, new Gauchissement { faite = new float2(0, 1), sommet = 1 }, float4.zero, new float4(-1, -1, 1, 1), 0, cle)).ToArray(); maillages[cle] = m; aDetruire.AddRange(m); return m;
        }

        // Une roue se crotte à la jante, non au moyeu : la terre y suit le rayon, où qu'elle en soit de son tour.
        static Mesh Crotter(Mesh de)
        {
            var m = Instantiate(de); var points = de.vertices; var lieux = new List<Vector4>(); de.GetUVs(2, lieux); for (int v = 0; v < points.Length; v++) { var l = lieux[v]; l.x = math.lerp(0.1f, 0.012f, math.smoothstep(0.2f, 0.6f, math.length(((float3)points[v]).yz))); lieux[v] = l; } m.SetUVs(2, lieux); return m;
        }

        // Une bête d'une seule pièce, portée désormais par ses os.
        static Mesh Porter(Mesh de)
        {
            var m = new Mesh { name = de.name + " en marche", indexFormat = de.indexFormat }; var points = de.vertices; var poids = new BoneWeight[points.Length]; var uv = new List<Vector4>();
            for (int v = 0; v < points.Length; v++) { PasDuCheval.Porter(points[v], out int a, out int b, out float part); poids[v] = part > 0.5f ? new BoneWeight { boneIndex0 = b, weight0 = part, boneIndex1 = a, weight1 = 1 - part } : new BoneWeight { boneIndex0 = a, weight0 = 1 - part, boneIndex1 = b, weight1 = part }; }
            m.vertices = points; m.normals = de.normals; m.colors32 = de.colors32; for (int k = 0; k < 3; k++) { de.GetUVs(k, uv); m.SetUVs(k, uv); } m.triangles = de.triangles; m.boneWeights = poids; m.bindposes = Enumerable.Range(0, PasDuCheval.OS).Select(k => Matrix4x4.Translate(-(Vector3)PasDuCheval.Repos(k))).ToArray(); m.bounds = de.bounds; return m;
        }

        void OnDestroy() { foreach (var o in aDetruire) if (o != null) Destroy(o); }
    }
}
