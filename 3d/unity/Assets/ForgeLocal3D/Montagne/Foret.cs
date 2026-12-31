using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Un arbre à planter : son pied, sa taille (1, celle de son modèle), son lacet en radians, le rang de son essence.
    public struct Plant
    {
        public float3 ou;
        public float taille, lacet, hasard;
        public int essence;
    }

    // Tous les arbres de la vue. De près, chacun est un maillage ; au-delà de `LOIN`, un carré qui porte son cliché. Les
    // clichés se prennent une fois, au démarrage, sur les maillages eux-mêmes : le lointain ressemble donc au proche, et
    // aucune image de plus ne s'embarque. À chaque caméra, on trie les arbres des carreaux qu'elle voit.
    public sealed class Foret : MonoBehaviour
    {
        const int AZIMUTS = 8, HAUTEURS = 2, CASE = 128;   // la grille des clichés : colonnes, et côté d'une case en pixels
        const float CARREAU = 96, PROCHE = 1056;           // le côté d'un carreau d'arbres, en mètres ; quatre fois plus grand au-delà de `PROCHE`
        const float PRES = 85, FONDU = 5;                  // jusqu'où un arbre garde son maillage le plus fin
        static readonly Vector2 LOIN = new Vector2(118, 130); // où le cliché paraît, où il est entier
        const float OMBRE = 150;                           // les arbres plus loin ne portent pas d'ombre
        static readonly float[] VUES = { 8, 48 };          // les hauteurs de vue des clichés, en degrés

        static readonly int ARBRES = Shader.PropertyToID("_Arbres"), PREMIER = Shader.PropertyToID("_Premier");

        [StructLayout(LayoutKind.Sequential)]
        struct ArbrePlante { public float3 ou; public float taille; public float2 tour; public float hasard, marque; } // `hasard` : son tirage, de 0 à 1, plus huit fois la densité du bois autour de lui
        struct Carreau { public int debut, nombre; public float3 bas, haut; }

        struct Teinte { public Color32 roux, or; public bool tombe; }
        static readonly Dictionary<string, Teinte> TEINTES = new Dictionary<string, Teinte>(StringComparer.Ordinal)
        {
            ["sapin"] = new Teinte { roux = new Color32(90, 100, 60, 255), or = new Color32(90, 100, 60, 255), tombe = false },
            ["meleze"] = new Teinte { roux = new Color32(190, 126, 44, 255), or = new Color32(208, 160, 66, 255), tombe = true },
            ["hetre"] = new Teinte { roux = new Color32(118, 50, 28, 255), or = new Color32(186, 116, 46, 255), tombe = true },
            ["frene"] = new Teinte { roux = new Color32(176, 148, 62, 255), or = new Color32(132, 118, 54, 255), tombe = true },
            ["fruitier"] = new Teinte { roux = new Color32(146, 70, 42, 255), or = new Color32(186, 122, 54, 255), tombe = true },
            ["buisson"] = new Teinte { roux = new Color32(136, 82, 50, 255), or = new Color32(122, 112, 62, 255), tombe = true },
            ["tilleul"] = new Teinte { roux = new Color32(196, 150, 56, 255), or = new Color32(206, 172, 78, 255), tombe = true },
            ["saule"] = new Teinte { roux = new Color32(172, 160, 78, 255), or = new Color32(138, 140, 70, 255), tombe = true },
            ["if"] = new Teinte { roux = new Color32(78, 92, 54, 255), or = new Color32(78, 92, 54, 255), tombe = false },
            ["houx"] = new Teinte { roux = new Color32(84, 98, 56, 255), or = new Color32(84, 98, 56, 255), tombe = false },
        };

        ArbresDeMontagne modeles; Material proche, lointain; RenderTexture couleurs, normales;
        NativeArray<ArbrePlante> tous; NativeList<ArbrePlante> tries; NativeArray<int> comptes; NativeList<int> candidats;
        readonly List<Carreau> carreaux = new List<Carreau>();
        GraphicsBuffer tampon, tamponProche; MaterialPropertyBlock bloc;
        readonly Plane[] plans = new Plane[6];

        public int Nombre => tous.IsCreated ? tous.Length : 0;
        public int Tombes { get { int n = 0; foreach (int k in entames.Values) n += k; return n; } } // ceux qu'on a coupés
        float[] pleines; readonly Dictionary<int, int> entames = new Dictionary<int, int>();         // leur taille d'avant la hache ; combien manquent, par carreau entamé

        public void Preparer(ReglagesDeMontagne reglages)
        {
            modeles = reglages.arbres;
            if (modeles == null || modeles.essences.Length == 0) throw new InvalidOperationException("ville de montagne sans arbres : refaire les réglages");
            proche = new Material(reglages.shaderArbre) { name = "Arbre" }; proche.SetTexture("_Planche", modeles.planche); proche.SetTexture("_Relief", modeles.relief);
            lointain = new Material(reglages.shaderArbreLoin) { name = "Arbre lointain" };
            bloc = new MaterialPropertyBlock();
            Photographier();
            RenderPipelineManager.beginCameraRendering += Dessiner;
        }

        // ---------- Les clichés ----------

        void Photographier()
        {
            int colonnes = AZIMUTS * HAUTEURS, rangees = 0, n = modeles.essences.Length;
            var roux = new Vector4[ArbresDeMontagne.ESSENCES_MAX]; var or = new Vector4[ArbresDeMontagne.ESSENCES_MAX]; var forme = new Vector4[ArbresDeMontagne.ESSENCES_MAX];
            for (int i = 0; i < n; i++)
            {
                var e = modeles.essences[i];
                if (!TEINTES.TryGetValue(e.Espece, out var t)) throw new InvalidOperationException("essence sans couleurs d'automne : " + e.nom);
                Color a = ((Color)t.roux).linear, b = ((Color)t.or).linear;
                roux[i] = new Vector4(a.r, a.g, a.b, t.tombe ? 1 : 0); or[i] = new Vector4(b.r, b.g, b.b, 0);
                float bas = e.bas.y, demi = Mathf.Max((e.haut.y - bas) / 2, Mathf.Max(e.haut.x, -e.bas.x), Mathf.Max(e.haut.z, -e.bas.z));
                forme[i] = new Vector4((e.haut.y + bas) / 2, demi * 1.03f, rangees, 0);
                rangees += t.tombe ? 2 : 1;
            }
            var d = new RenderTextureDescriptor(colonnes * CASE, rangees * CASE, RenderTextureFormat.ARGB32, 0) { useMipMap = true, autoGenerateMips = false, sRGB = true };
            couleurs = new RenderTexture(d) { name = "Clichés des arbres", filterMode = FilterMode.Trilinear, wrapMode = TextureWrapMode.Clamp, anisoLevel = 1 };
            d.sRGB = false; normales = new RenderTexture(d) { name = "Normales des clichés", filterMode = FilterMode.Trilinear, wrapMode = TextureWrapMode.Clamp };
            var profondeur = RenderTexture.GetTemporary(d.width, d.height, 24, RenderTextureFormat.Depth);
            couleurs.Create(); normales.Create();
            int passe = proche.FindPass("Cliche");
            using (var cmd = new CommandBuffer { name = "Clichés des arbres" })
            {
                cmd.SetRenderTarget(new RenderTargetIdentifier[] { couleurs, normales }, profondeur);
                cmd.ClearRenderTarget(true, true, Color.clear, 1);
                for (int i = 0; i < n; i++)
                    for (int nu = 0; nu < (roux[i].w > 0 ? 2 : 1); nu++)
                        for (int c = 0; c < colonnes; c++)
                        {
                            float az = c % AZIMUTS * Mathf.PI * 2 / AZIMUTS, el = VUES[c / AZIMUTS] * Mathf.Deg2Rad;
                            var vers = new Vector3(Mathf.Sin(az) * Mathf.Cos(el), Mathf.Sin(el), Mathf.Cos(az) * Mathf.Cos(el));
                            Vector3 droite = new Vector3(vers.z, 0, -vers.x).normalized, haut = Vector3.Cross(vers, droite), milieu = new Vector3(0, forme[i].x, 0);
                            float r = forme[i].y; var m = Matrix4x4.zero;
                            // La case dans la planche : le même repère que le carré de `ArbreLoin.shader`.
                            void Ligne(int l, Vector3 axe, float rang, float sur) { for (int k = 0; k < 3; k++) m[l, k] = axe[k] / r / sur; m[l, 3] = (-Vector3.Dot(axe, milieu) / r + 1 + 2 * rang) / sur - 1; }
                            Ligne(0, droite, c, colonnes); Ligne(1, haut, forme[i].z + nu, rangees);
                            for (int k = 0; k < 3; k++) m[2, k] = -vers[k] / (4 * r);
                            m[2, 3] = 0.5f + Vector3.Dot(vers, milieu) / (4 * r); m[3, 3] = 1;
                            var b = new MaterialPropertyBlock(); b.SetMatrix("_VueDuCliche", CarteDuCiel.Orienter(m)); b.SetFloat("_FeuillesDuCliche", nu == 0 ? 1 : 0);
                            cmd.DrawMesh(modeles.essences[i].proche, Matrix4x4.identity, proche, 0, passe, b);
                        }
                cmd.GenerateMips(couleurs); cmd.GenerateMips(normales);
                Graphics.ExecuteCommandBuffer(cmd);
            }
            RenderTexture.ReleaseTemporary(profondeur);
            lointain.SetTexture("_Cliches", couleurs); lointain.SetTexture("_ClichesNormales", normales);
            lointain.SetVector("_ClichesCadre", new Vector4(1f / colonnes, 1f / rangees, CASE, 0)); lointain.SetVector("_Loin", LOIN);
            Shader.SetGlobalVectorArray("_EssenceRoux", roux); Shader.SetGlobalVectorArray("_EssenceOr", or); Shader.SetGlobalVectorArray("_EssenceForme", forme);
        }

        // ---------- Planter ----------

        public void Planter(List<Plant> plants)
        {
            Arracher();
            if (plants.Count == 0) return;
            long Cle(Plant p)
            {
                bool loin = math.cmax(math.abs(p.ou.xz)) > PROCHE; float c = loin ? CARREAU * 4 : CARREAU;
                return ((loin ? 1L : 0L) << 62) + ((long)(math.floor(p.ou.z / c) + 100000) << 24) + (int)(math.floor(p.ou.x / c) + 100000);
            }
            var ordre = new List<Plant>(plants); ordre.Sort((a, b) => { int c = Cle(a).CompareTo(Cle(b)); return c != 0 ? c : a.ou.x != b.ou.x ? a.ou.x.CompareTo(b.ou.x) : a.ou.z.CompareTo(b.ou.z); });
            tous = new NativeArray<ArbrePlante>(ordre.Count, Allocator.Persistent);
            long cle = 0; var c0 = new Carreau();
            for (int i = 0; i < ordre.Count; i++)
            {
                var p = ordre[i];
                if (p.essence < 0 || p.essence >= modeles.essences.Length) throw new ArgumentException("essence hors du kit : " + p.essence, nameof(plants));
                if (i == 0 || Cle(p) != cle) { if (i > 0) carreaux.Add(c0); cle = Cle(p); c0 = new Carreau { debut = i, bas = p.ou, haut = p.ou }; }
                float3 large = new float3(8, 0, 8) * p.taille;
                c0.nombre++; c0.bas = math.min(c0.bas, p.ou - large - new float3(0, 1, 0)); c0.haut = math.max(c0.haut, p.ou + large + new float3(0, modeles.essences[p.essence].haut.y * p.taille + 1, 0));
                tous[i] = new ArbrePlante { ou = p.ou, taille = p.taille, tour = new float2(math.cos(p.lacet), math.sin(p.lacet)), hasard = p.hasard, marque = p.essence };
            }
            carreaux.Add(c0);
            new Serrer { arbres = tous }.Run();
            pleines = new float[tous.Length]; for (int i = 0; i < pleines.Length; i++) pleines[i] = tous[i].taille; entames.Clear();
            tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, tous.Length, 32); tampon.SetData(tous);
            tries = new NativeList<ArbrePlante>(4096, Allocator.Persistent); candidats = new NativeList<int>(64, Allocator.Persistent);
            comptes = new NativeArray<int>(modeles.essences.Length * 3 + 1, Allocator.Persistent);
        }

        // Fait tomber les arbres que `coupe` désigne, d'après leur pied et leur tirage de 0 à 1, et relève les autres. `touche` : dans ce
        // rectangle de sol, un arbre peut tomber ; ailleurs, on ne regarde que là où il en manque.
        public void Couper(Func<float2, float2, bool> touche, Func<float2, float, bool> coupe)
        {
            if (!tous.IsCreated) return;
            for (int k = 0; k < carreaux.Count; k++)
            {
                var c = carreaux[k]; if (!touche(c.bas.xz, c.haut.xz) && !entames.ContainsKey(k)) continue; bool change = false; int tombes = 0;
                for (int i = c.debut; i < c.debut + c.nombre; i++)
                {
                    var a = tous[i]; bool tombe = coupe(a.ou.xz, math.frac(a.hasard)); if (tombe) tombes++;
                    float taille = tombe ? 0 : pleines[i]; if (a.taille == taille) continue; a.taille = taille; tous[i] = a; change = true;
                }
                if (tombes > 0) entames[k] = tombes; else entames.Remove(k); if (change) tampon.SetData(tous, c.debut, c.debut, c.nombre);
            }
        }

        // Ceux qu'on a coupés dans ce rectangle : leur pied, la hauteur qu'ils avaient, leur tirage de 0 à 1.
        public List<(float3 ou, float hauteur, float tirage)> Abattus(float2 bas, float2 haut)
        {
            var liste = new List<(float3, float, float)>(); var rangs = new List<int>(entames.Keys); rangs.Sort();
            foreach (int k in rangs)
            {
                var c = carreaux[k]; if (math.any(c.haut.xz < bas) || math.any(c.bas.xz > haut)) continue; for (int i = c.debut; i < c.debut + c.nombre; i++) { var a = tous[i]; if (a.taille == 0 && math.all(a.ou.xz >= bas) && math.all(a.ou.xz <= haut)) liste.Add((a.ou, modeles.essences[(int)a.marque].haut.y * pleines[i], math.frac(a.hasard))); }
            }
            return liste;
        }

        // Combien de voisins chaque arbre a dans un rayon de quatorze mètres : un arbre de plein bois ne reçoit la lumière que d'en
        // haut, un arbre seul de partout.
        [BurstCompile]
        struct Serrer : IJob
        {
            public NativeArray<ArbrePlante> arbres;
            public void Execute()
            {
                const float C = 14; var cases = new NativeParallelMultiHashMap<int2, int>(arbres.Length, Allocator.Temp);
                for (int i = 0; i < arbres.Length; i++) cases.Add((int2)math.floor(arbres[i].ou.xz / C), i);
                for (int i = 0; i < arbres.Length; i++)
                {
                    var a = arbres[i]; int2 c = (int2)math.floor(a.ou.xz / C); int n = -1;
                    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) if (cases.TryGetFirstValue(c + new int2(x, y), out int k, out var suite)) do { if (math.distancesq(arbres[k].ou.xz, a.ou.xz) < C * C) n++; } while (cases.TryGetNextValue(out k, ref suite));
                    a.hasard = math.min(math.frac(a.hasard), 0.999f) + math.floor(math.saturate(n / 9f) * 7.99f); arbres[i] = a;
                }
                cases.Dispose();
            }
        }

        void Arracher()
        {
            carreaux.Clear();
            if (tous.IsCreated) tous.Dispose();
            if (tries.IsCreated) tries.Dispose();
            if (candidats.IsCreated) candidats.Dispose();
            if (comptes.IsCreated) comptes.Dispose();
            tampon?.Dispose(); tampon = null;
        }

        // ---------- Dessiner ----------

        void Dessiner(ScriptableRenderContext _, Camera camera)
        {
            if (!isActiveAndEnabled || !tous.IsCreated || camera.cameraType == CameraType.Preview || camera.cameraType == CameraType.Reflection) return;
            GeometryUtility.CalculateFrustumPlanes(camera, plans);
            float3 oeil = camera.transform.position; candidats.Clear();
            float portee = LOIN.y * 1.25f, portee2 = GraphicsSettings.currentRenderPipeline is UnityEngine.Rendering.Universal.UniversalRenderPipelineAsset u ? u.shadowDistance : 0;
            for (int i = 0; i < carreaux.Count; i++)
            {
                var c = carreaux[i]; var boite = new Bounds(); boite.SetMinMax(c.bas, c.haut);
                float ecart = math.distance(oeil, math.clamp(oeil, c.bas, c.haut));
                if (ecart < portee) candidats.Add(i);
                // Un arbre hors de l'image y porte encore son ombre : son carreau se garde s'il est à portée du soleil.
                bool ombre = ecart < portee2; if (ombre) boite.Expand(24);
                if (!GeometryUtility.TestPlanesAABB(plans, boite) || math.distance(oeil, math.select(c.bas, c.haut, oeil < (c.bas + c.haut) / 2)) < LOIN.x * 0.6f) continue;
                bloc.Clear(); bloc.SetBuffer(ARBRES, tampon); bloc.SetFloat(PREMIER, c.debut);
                Graphics.RenderPrimitives(new RenderParams(lointain) { worldBounds = boite, matProps = bloc, camera = camera, shadowCastingMode = ombre ? ShadowCastingMode.On : ShadowCastingMode.Off, receiveShadows = true, layer = gameObject.layer }, MeshTopology.Triangles, 6, c.nombre);
            }
            if (candidats.Length == 0) return;

            var bornes = new NativeArray<int2>(candidats.Length, Allocator.TempJob);
            for (int i = 0; i < candidats.Length; i++) bornes[i] = new int2(carreaux[candidats[i]].debut, carreaux[candidats[i]].nombre);
            var p6 = new NativeArray<float4>(6, Allocator.TempJob); for (int i = 0; i < 6; i++) p6[i] = new float4(plans[i].normal, plans[i].distance);
            var hauteurs = new NativeArray<float>(modeles.essences.Length, Allocator.TempJob); for (int i = 0; i < hauteurs.Length; i++) hauteurs[i] = modeles.essences[i].haut.y;
            new Tri { tous = tous, bornes = bornes, plans = p6, hauteurs = hauteurs, oeil = oeil, loin = LOIN, tries = tries, comptes = comptes }.Run();
            bornes.Dispose(); p6.Dispose(); hauteurs.Dispose();
            if (tries.Length == 0) return;
            if (tamponProche == null || tamponProche.count < tries.Length)
            {
                tamponProche?.Dispose();
                tamponProche = new GraphicsBuffer(GraphicsBuffer.Target.Structured, math.max(1024, tries.Length * 3 / 2), 32);
            }
            tamponProche.SetData(tries.AsArray());
            var autour = new Bounds(oeil, Vector3.one * (portee * 2 + 60));
            for (int q = 0; q < comptes.Length - 1; q++)
            {
                int nombre = comptes[q + 1] - comptes[q]; if (nombre == 0) continue;
                int genre = q % 3; var essence = modeles.essences[q / 3];
                bloc.Clear(); bloc.SetBuffer(ARBRES, tamponProche); bloc.SetFloat(PREMIER, comptes[q]);
                Graphics.RenderMeshPrimitives(new RenderParams(proche) { worldBounds = autour, matProps = bloc, camera = camera, receiveShadows = true, layer = gameObject.layer,
                    shadowCastingMode = genre == 2 ? ShadowCastingMode.ShadowsOnly : ShadowCastingMode.Off }, genre == 0 ? essence.proche : essence.moyen, 0, nombre);
            }
        }

        // Range les arbres proches par essence et par usage : le maillage fin, le moyen, l'ombre. Un arbre qui change de niveau
        // figure dans les deux, avec deux fondus qui se complètent.
        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Tri : IJob
        {
            [ReadOnly] public NativeArray<ArbrePlante> tous; [ReadOnly] public NativeArray<int2> bornes; [ReadOnly] public NativeArray<float4> plans; [ReadOnly] public NativeArray<float> hauteurs;
            public float3 oeil; public float2 loin;
            public NativeList<ArbrePlante> tries; public NativeArray<int> comptes;

            public void Execute()
            {
                for (int i = 0; i < comptes.Length; i++) comptes[i] = 0;
                Passer(false);
                int total = 0;
                for (int i = 0; i < comptes.Length; i++) { int c = comptes[i]; comptes[i] = total; total += c; }
                tries.ResizeUninitialized(total);
                if (total == 0) return;
                Passer(true);
                // `comptes[q]` a glissé jusqu'au début du suivant : on le ramène.
                for (int i = comptes.Length - 1; i > 0; i--) comptes[i] = comptes[i - 1];
                comptes[0] = 0;
            }

            void Passer(bool ecrire)
            {
                for (int b = 0; b < bornes.Length; b++)
                    for (int i = bornes[b].x; i < bornes[b].x + bornes[b].y; i++)
                    {
                        var a = tous[i]; if (a.taille <= 0) continue; int e = (int)a.marque; float h = hauteurs[e] * a.taille;
                        float3 milieu = a.ou + new float3(0, h / 2, 0);
                        float d = math.distance(milieu, oeil), k = 0.6f + 0.4f * a.taille;
                        if (d < OMBRE) Ranger(a, e * 3 + 2, 1, ecrire);
                        float cliche = math.saturate((d - loin.x * k) / math.max(1, loin.y - loin.x));
                        if (cliche >= 1) continue;
                        bool vu = true;
                        for (int q = 0; q < 6 && vu; q++) vu = math.dot(plans[q].xyz, milieu) + plans[q].w > -h * 0.62f;
                        if (!vu) continue;
                        float moyen = math.saturate((d - PRES * k) / FONDU);
                        if (moyen < 1) Ranger(a, e * 3, moyen <= 0 ? 1 : 1 - moyen, ecrire);
                        if (moyen > 0) Ranger(a, e * 3 + 1, cliche > 0 ? cliche - 1 : moyen >= 1 ? 1 : -moyen, ecrire);
                    }
            }

            void Ranger(ArbrePlante a, int q, float fondu, bool ecrire)
            {
                if (ecrire) { a.marque = math.floor(a.marque) + (math.clamp(fondu, -0.999f, 1) + 1) / 4; tries[comptes[q]] = a; }
                comptes[q]++;
            }
        }

        void OnDestroy()
        {
            RenderPipelineManager.beginCameraRendering -= Dessiner;
            Arracher(); tamponProche?.Dispose();
            foreach (var t in new[] { couleurs, normales }) if (t != null) { t.Release(); Destroy(t); }
            if (proche != null) Destroy(proche);
            if (lointain != null) Destroy(lointain);
        }
    }
}
