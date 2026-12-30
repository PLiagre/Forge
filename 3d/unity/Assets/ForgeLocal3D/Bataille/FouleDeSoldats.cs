using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Forge.Montagne;
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Forge.Bataille
{
    // Ce qu'un homme porte toute la bataille : ses teintes, le rang de ses armes, un hasard à lui. Une teinte se rapporte à l'étoffe
    // neutre des images, comme celles des gens de la ville.
    public struct Habit { public float3 livree, drap, chausses; public float armes, hasard, taille, boue; }

    // Les soldats, dessinés tous ensemble : un appel par corps et par niveau de détail, quel que soit leur nombre. Elle reçoit des hommes
    // et leurs habits, et ne sait rien de la bataille.
    public sealed class FouleDeSoldats : MonoBehaviour
    {
        [StructLayout(LayoutKind.Sequential)] struct Soldat { public float4 place, geste, avant, livree, drap, chausses, marque, tenue; }
        [StructLayout(LayoutKind.Sequential)] struct Montre { public uint rang; public float fondu; }
        struct Classe { public sbyte niveau, ombre; public float fondu; } // −1 : pas dessiné ; un fondu sous 1 le dessine aussi au niveau suivant
        struct Boite { public float3 bas, haut; }

        const int NIVEAUX = Soldats.NIVEAUX, ANNEAUX = 4; const float FONDU = 0.14f, MARGE_D_OMBRE = 16;
        // Ce que le tri lit, à part : Burst ne sait compiler une constante que si rien d'autre ne naît avec elle.
        static class Paliers
        {
            public static readonly float4 SEUILS = new float4(0.21f, 0.058f, 0.017f, 0.0013f); // la part de la hauteur de l'écran où chaque niveau commence
            public static readonly float4 BORDS = new float4(16, 48, 130, 1e6f);               // jusqu'où va chaque anneau d'ombres, en mètres : une cascade ne reçoit que les siens
        }
        static readonly int[] NIVEAU_DE_L_OMBRE = { 1, 2, 3, 3 };
        static readonly int SOLDATS = Shader.PropertyToID("_Soldats"), MONTRES = Shader.PropertyToID("_Montres"), PREMIER = Shader.PropertyToID("_PremierMontre"), ARMES = Shader.PropertyToID("_Armes");

        IReadOnlyList<CorpsDeMontagne> corps; Material[] materiaux; NativeArray<float> tailles; GraphicsBuffer tamponDesSoldats, tamponDesMontres; MaterialPropertyBlock bloc; bool abonnee; readonly Plane[] plans = new Plane[6];
        NativeArray<Soldat> soldats; NativeArray<Habit> habits; NativeArray<byte> corpsDe; NativeArray<Classe> classes; NativeArray<Montre> montres; NativeArray<int> comptes; NativeArray<Boite> boites; int nombre; bool aEnvoyer;
        public int Vus { get; private set; }                       // ceux que la dernière image a dessinés
        public int[] VusParNiveau { get; } = new int[NIVEAUX];
        public bool Ombres = true;

        public void Preparer(Shader shader, IReadOnlyList<CorpsDeMontagne> corps, Texture2DArray armes)
        {
            if (shader == null || corps == null || corps.Count == 0) throw new InvalidOperationException("une armée sans shader ou sans corps : refaire les réglages de la bataille");
            Vider(); this.corps = corps; materiaux = new Material[corps.Count]; tailles = new NativeArray<float>(corps.Count, Allocator.Persistent);
            for (int i = 0; i < corps.Count; i++)
            {
                if (corps[i] == null || corps[i].niveaux.Length != NIVEAUX) throw new InvalidOperationException("un soldat sans ses " + NIVEAUX + " niveaux de détail : " + (corps[i] == null ? "rang " + i : corps[i].id));
                materiaux[i] = new Material(shader) { name = "Soldat " + corps[i].id }; corps[i].Remplir(materiaux[i]); if (armes != null) materiaux[i].SetTexture(ARMES, armes); tailles[i] = corps[i].taille;
            }
            bloc = new MaterialPropertyBlock(); if (!abonnee) { RenderPipelineManager.beginCameraRendering += Dessiner; abonnee = true; }
        }

        // Les habits de tous, une fois pour la bataille.
        public void Vetir(IReadOnlyList<Habit> tous)
        {
            nombre = tous.Count; Rendre(); if (nombre == 0) return; soldats = new NativeArray<Soldat>(nombre, Allocator.Persistent); habits = new NativeArray<Habit>(nombre, Allocator.Persistent); for (int i = 0; i < nombre; i++) habits[i] = tous[i]; corpsDe = new NativeArray<byte>(nombre, Allocator.Persistent);
            classes = new NativeArray<Classe>(nombre, Allocator.Persistent); montres = new NativeArray<Montre>(nombre * 3, Allocator.Persistent); int cases = corps.Count * (NIVEAUX + ANNEAUX); comptes = new NativeArray<int>(cases, Allocator.Persistent); boites = new NativeArray<Boite>(cases, Allocator.Persistent);
            tamponDesSoldats = new GraphicsBuffer(GraphicsBuffer.Target.Structured, nombre, Marshal.SizeOf<Soldat>()); tamponDesMontres = new GraphicsBuffer(GraphicsBuffer.Target.Structured, nombre * 3, Marshal.SizeOf<Montre>());
        }

        // Les hommes à cette image. `lueurs` : par troupe, la lueur de celles qu'on a choisies.
        public void Montrer(NativeArray<Homme> hommes, NativeArray<GesteCuit> gestes, in Relief relief, NativeArray<float> lueurs)
        {
            if (hommes.Length != nombre) throw new InvalidOperationException(hommes.Length + " hommes pour " + nombre + " habits"); if (nombre == 0) return;
            new Habiller { hommes = hommes, habits = habits, gestes = gestes, relief = relief, lueurs = lueurs, soldats = soldats, corpsDe = corpsDe }.Schedule(nombre, 128).Complete(); aEnvoyer = true;
        }

        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Habiller : IJobParallelFor
        {
            [ReadOnly] public NativeArray<Homme> hommes; [ReadOnly] public NativeArray<Habit> habits; [ReadOnly] public NativeArray<GesteCuit> gestes; [ReadOnly] public Relief relief; [ReadOnly] public NativeArray<float> lueurs; [WriteOnly] public NativeArray<Soldat> soldats; [WriteOnly] public NativeArray<byte> corpsDe;
            static float4 Image(in GesteCuit g, float temps, float w)
            {
                float f = temps * g.cadence; if (g.boucle) f -= math.floor(f / g.images) * g.images; else f = math.clamp(f, 0, g.images - 1); int a = math.min((int)f, g.images - 1); int b = g.boucle ? (a + 1) % g.images : math.min(a + 1, g.images - 1); return new float4(g.debut + a, g.debut + b, f - a, w);
            }
            public void Execute(int i)
            {
                var h = hommes[i]; var v = habits[i]; int r = h.corps * HommesDeBataille.GESTES; float3 sol = relief.Lire(h.ou); bool tombe = h.etat == EtatDHomme.Tombe; corpsDe[i] = h.corps;
                // Un homme qui quitte le champ s'éteint : le tri lit ce qu'on voit encore de lui dans le signe de sa boue.
                bool part = h.presence < 1 && h.presence > 0;
                soldats[i] = new Soldat
                {
                    place = new float4(h.ou.x, h.etat == EtatDHomme.Absent || h.presence <= 0 ? -1e6f : sol.x + h.hauteur, h.ou.y, h.cap), geste = Image(gestes[r + h.geste], h.temps, v.taille), avant = Image(gestes[r + h.avant], h.tempsAvant, h.fondu),
                    livree = new float4(v.livree, part ? -h.presence : tombe ? 1 : v.boue), drap = new float4(v.drap, tombe ? math.saturate(h.temps - 0.4f) : 0), chausses = new float4(v.chausses, v.hasard), marque = new float4(v.armes, h.hauteur > 0.5f ? 0 : sol.yz, tombe || h.etat != EtatDHomme.EnRang ? 0 : lueurs[h.troupe]), tenue = new float4(h.penche, 0, 0),
                };
            }
        }

        // Le niveau de chacun pour cette caméra, d'après la place qu'il prend à l'écran, et l'anneau où tombe son ombre.
        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Classer : IJobParallelFor
        {
            [ReadOnly] public NativeArray<Soldat> soldats; [ReadOnly] public NativeArray<byte> corpsDe; [ReadOnly] public NativeArray<float> tailles; [WriteOnly] public NativeArray<Classe> classes;
            public float3 oeil; public float ouvert, portee; public float4x4 cotes; // `cotes` : la gauche, la droite, le bas et le haut de l'image
            public void Execute(int i)
            {
                var s = soldats[i]; var c = new Classe { niveau = -1, ombre = -1, fondu = 1 }; if (s.place.y < -1e5f) { classes[i] = c; return; }
                float h = tailles[corpsDe[i]] * s.geste.w; var milieu = new float4(s.place.x, s.place.y + h * 0.5f, s.place.z, 1); float d = math.max(0.3f, math.distance(oeil, milieu.xyz)), part = h / (d * ouvert);
                if (part < Paliers.SEUILS.w) { classes[i] = c; return; }
                float dehors = math.cmin(math.mul(math.transpose(cotes), milieu)); bool aTerre = s.drap.w > 0.5f;
                if (d < (aTerre ? math.min(portee, Paliers.BORDS.y) : portee) && dehors > -MARGE_D_OMBRE) c.ombre = (sbyte)(d < Paliers.BORDS.x ? 0 : d < Paliers.BORDS.y ? 1 : d < Paliers.BORDS.z ? 2 : 3);
                if (dehors > -h * 0.8f)
                {
                    int k = part > Paliers.SEUILS.x ? 0 : part > Paliers.SEUILS.y ? 1 : part > Paliers.SEUILS.z ? 2 : 3; float presence = s.livree.w < 0 ? -s.livree.w : 1; c.niveau = (sbyte)k;
                    if (presence < 1) c.fondu = math.max(0.001f, presence) + 2; else if (k < 3) c.fondu = math.max(0.001f, math.saturate(math.unlerp(Paliers.SEUILS[k], Paliers.SEUILS[k] * (1 + FONDU), part)));
                }
                classes[i] = c;
            }
        }

        // Range les dessinés par corps et par niveau, puis les ombres par corps et par anneau, chacun avec la boîte qui les tient.
        [BurstCompile]
        struct Trier : IJob
        {
            [ReadOnly] public NativeArray<Classe> classes; [ReadOnly] public NativeArray<byte> corpsDe; [ReadOnly] public NativeArray<Soldat> soldats; public NativeArray<Montre> montres; public NativeArray<int> comptes; public NativeArray<Boite> boites; public int corps;
            public void Execute()
            {
                int par = NIVEAUX + ANNEAUX; for (int k = 0; k < comptes.Length; k++) { comptes[k] = 0; boites[k] = new Boite { bas = 1e9f, haut = -1e9f }; }
                for (int i = 0; i < classes.Length; i++)
                {
                    var c = classes[i]; int r = corpsDe[i] * par; if (c.niveau >= 0) { comptes[r + c.niveau]++; if (c.fondu < 1) comptes[r + c.niveau + 1]++; }
                    if (c.ombre >= 0) { int o = r + NIVEAUX + c.ombre; comptes[o]++; var b = boites[o]; float3 p = soldats[i].place.xyz; b.bas = math.min(b.bas, p); b.haut = math.max(b.haut, p); boites[o] = b; }
                }
                var debuts = new NativeArray<int>(comptes.Length, Allocator.Temp); int n = 0; for (int k = 0; k < comptes.Length; k++) { debuts[k] = n; n += comptes[k]; }
                for (int i = 0; i < classes.Length; i++)
                {
                    var c = classes[i]; int r = corpsDe[i] * par;
                    if (c.niveau >= 0)
                    {
                        bool part = c.fondu > 1.5f; montres[debuts[r + c.niveau]++] = new Montre { rang = (uint)i, fondu = part ? c.fondu - 2 : c.fondu }; if (c.fondu < 1) montres[debuts[r + c.niveau + 1]++] = new Montre { rang = (uint)i, fondu = -c.fondu };
                    }
                    if (c.ombre >= 0) montres[debuts[r + NIVEAUX + c.ombre]++] = new Montre { rang = (uint)i, fondu = 1 };
                }
                debuts.Dispose();
            }
        }

        void Dessiner(ScriptableRenderContext _, Camera camera)
        {
            if (!isActiveAndEnabled || nombre == 0 || camera.cameraType == CameraType.Preview || camera.cameraType == CameraType.Reflection) return;
            GeometryUtility.CalculateFrustumPlanes(camera, plans); float4 P(int k) => new float4(plans[k].normal, plans[k].distance); float portee = Ombres && GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset u ? u.shadowDistance : 0;
            var fil = new Classer { soldats = soldats, corpsDe = corpsDe, tailles = tailles, classes = classes, oeil = camera.transform.position, ouvert = 2 * Mathf.Tan(camera.fieldOfView * Mathf.Deg2Rad / 2), portee = portee, cotes = new float4x4(P(0), P(1), P(2), P(3)) }.Schedule(nombre, 256);
            new Trier { classes = classes, corpsDe = corpsDe, soldats = soldats, montres = montres, comptes = comptes, boites = boites, corps = corps.Count }.Schedule(fil).Complete();
            if (aEnvoyer) { tamponDesSoldats.SetData(soldats); aEnvoyer = false; } int total = 0; for (int k = 0; k < comptes.Length; k++) total += comptes[k]; if (total == 0) { Vus = 0; return; } tamponDesMontres.SetData(montres, 0, 0, total);
            int premier = 0; Vus = 0; Array.Clear(VusParNiveau, 0, NIVEAUX); var partout = new Bounds(camera.transform.position, Vector3.one * 4000);
            for (int c = 0; c < corps.Count; c++)
                for (int k = 0; k < NIVEAUX + ANNEAUX; k++)
                {
                    int n = comptes[c * (NIVEAUX + ANNEAUX) + k]; if (n == 0) continue; bool ombre = k >= NIVEAUX; var boite = partout; if (ombre) { var b = boites[c * (NIVEAUX + ANNEAUX) + k]; float t = tailles[c]; boite.SetMinMax((Vector3)b.bas - Vector3.one * t, (Vector3)b.haut + Vector3.one * t); } else { VusParNiveau[k] += n; Vus += n; }
                    bloc.Clear(); bloc.SetBuffer(SOLDATS, tamponDesSoldats); bloc.SetBuffer(MONTRES, tamponDesMontres); bloc.SetInteger(PREMIER, premier); premier += n;
                    Graphics.RenderMeshPrimitives(new RenderParams(materiaux[c]) { worldBounds = boite, matProps = bloc, camera = camera, receiveShadows = true, layer = gameObject.layer, shadowCastingMode = ombre ? ShadowCastingMode.ShadowsOnly : ShadowCastingMode.Off }, corps[c].niveaux[ombre ? NIVEAU_DE_L_OMBRE[k - NIVEAUX] : k], 0, n);
                }
        }

        void Rendre()
        {
            if (soldats.IsCreated) soldats.Dispose(); if (habits.IsCreated) habits.Dispose(); if (corpsDe.IsCreated) corpsDe.Dispose(); if (classes.IsCreated) classes.Dispose(); if (montres.IsCreated) montres.Dispose(); if (comptes.IsCreated) comptes.Dispose(); if (boites.IsCreated) boites.Dispose(); tamponDesSoldats?.Dispose(); tamponDesMontres?.Dispose(); tamponDesSoldats = tamponDesMontres = null;
        }
        void Vider() { nombre = 0; Rendre(); if (tailles.IsCreated) tailles.Dispose(); if (materiaux != null) foreach (var m in materiaux) if (m != null) Destroy(m); materiaux = null; }
        void OnDestroy() { if (abonnee) RenderPipelineManager.beginCameraRendering -= Dessiner; abonnee = false; Vider(); }
    }
}
