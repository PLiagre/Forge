using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Forge.Montagne
{
    // Un bâtiment dressé : ses niveaux de détail, et la maison composée dont il vient.
    public sealed class Batiment
    {
        public GameObject objet;
        public MaisonComposee maison;
        public readonly List<Renderer> rendus = new List<Renderer>(3);
    }

    // La racine d'une ville de montagne : elle charge le kit, la lumière et le sol, dresse les bâtiments qu'on lui décrit, et
    // tient à jour la carte du ciel. Elle ne décide ni du plan ni d'aucun nombre du monde.
    public sealed class VilleDeMontagne : MonoBehaviour
    {
        public ReglagesDeMontagne reglages;
        public Camera vue;
        public int anneauxDuSol = 8;

        public Ambiance Ambiance { get; private set; }
        public SolDeMontagne Sol { get; private set; }
        public Foret Foret { get; private set; }
        public KitCharge Kit { get; private set; }
        public Material Bati { get; private set; }
        public readonly List<Batiment> Batiments = new List<Batiment>();
        public readonly List<Batiment> Objets = new List<Batiment>();

        CarteDuCiel carte; Transform racineDesMaisons, racineDesObjets; RenderPipelineAsset precedent; float biais; bool pret;
        readonly Dictionary<(int, uint), Mesh[]> maillagesDesObjets = new Dictionary<(int, uint), Mesh[]>();
        readonly List<UnityEngine.Object> aDetruire = new List<UnityEngine.Object>();

        void Awake() => Preparer();

        public void Preparer()
        {
            if (pret) return;
            pret = true;
            if (reglages == null) throw new InvalidOperationException("ville de montagne sans réglages");
            // La ville a son propre rendu ; la carte retrouve le sien quand on la quitte.
            precedent = QualitySettings.renderPipeline;
            QualitySettings.renderPipeline = reglages.pipeline;
            biais = QualitySettings.lodBias; QualitySettings.lodBias = 1; // les seuils des niveaux de détail sont réglés pour un biais de 1
            Kit = new KitCharge(reglages.kit);
            Bati = new Material(reglages.shaderBati) { name = "Bâti de montagne", enableInstancing = true };
            Kit.Matieres.Remplir(Bati, "_BatiCouches");
            Bati.SetFloat("_RangDuVerre", Kit.Matieres.Indice("verre"));
            aDetruire.Add(Bati);
            racineDesMaisons = Racine("Maisons"); racineDesObjets = Racine("Objets");
            Ambiance = Racine("Lumière").gameObject.AddComponent<Ambiance>(); Ambiance.Preparer(reglages);
            Sol = Racine("Sol").gameObject.AddComponent<SolDeMontagne>(); Sol.Preparer(reglages, anneauxDuSol);
            Foret = Racine("Forêt").gameObject.AddComponent<Foret>(); Foret.Preparer(reglages);
            Racine("Herbe").gameObject.AddComponent<Herbe>().Preparer(reglages, Sol);
            carte = new CarteDuCiel(reglages);
            if (vue != null) Cadrer(vue);
        }

        Transform Racine(string nom) { var go = new GameObject(nom); go.transform.SetParent(transform, false); return go.transform; }

        // Les réglages d'image que la ville demande à une caméra.
        public static void Cadrer(Camera camera)
        {
            camera.allowHDR = true; camera.allowMSAA = false; camera.nearClipPlane = 0.08f; camera.farClipPlane = 30000; camera.clearFlags = CameraClearFlags.Skybox;
            var d = camera.GetUniversalAdditionalCameraData();
            d.renderPostProcessing = true; d.antialiasing = AntialiasingMode.TemporalAntiAliasing; d.dithering = true; d.stopNaN = true;
            d.taaSettings.quality = TemporalAAQuality.High; d.taaSettings.contrastAdaptiveSharpening = 0.35f; d.taaSettings.baseBlendFactor = 0.9f;
        }

        public Batiment Elever(FicheDeMaison fiche, Vector3 ou, float lacet, string nom) => Elever(CompositionDeMaison.Composer(Kit, fiche), fiche.sol, ou, lacet, nom);

        // Un bâtiment déjà composé : une maison, une tour, une chapelle. `sol` est le terrain aux coins de son emprise, depuis son
        // origine : les murs s'y salissent au pied.
        public Batiment Elever(MaisonComposee m, float4 sol, Vector3 ou, float lacet, string nom)
        {
            var b = new Batiment { maison = m };
            b.objet = Dresser(nom, racineDesMaisons, ou, lacet, b, k => Assemblage.Fondre(Kit, m.poses, k, m.teintes, m.gauchissement, sol, m.emprise, m.hasard, nom + " " + k), new[] { 0.32f, 0.085f, 0.006f }, true);
            Batiments.Add(b);
            return b;
        }

        // Un objet du kit posé seul : un puits, une charrette, un tonneau. Deux objets de même pièce et de même teinte
        // partagent leurs maillages.
        public Batiment Disposer(string piece, Vector3 ou, float lacet, uint graine = 1, float echelle = 1)
        {
            int rang = Kit.Rang(piece); uint teinte = graine % 7;
            if (!maillagesDesObjets.TryGetValue((rang, teinte), out var mailles))
            {
                var poses = new List<Pose> { new Pose { piece = rang, echelle = new float3(1) } };
                var teintes = CompositionDeMaison.TeinterUnObjet(Kit.Matieres, teinte + 11);
                mailles = new Mesh[KitDeMontagne.NIVEAUX];
                for (int k = 0; k < mailles.Length; k++)
                    mailles[k] = Assemblage.Fondre(Kit, poses, k, teintes, new Gauchissement { faite = new float2(0, 1), sommet = 1 }, float4.zero, new float4(-1, -1, 1, 1), (byte)(teinte * 31), piece + " " + k);
                maillagesDesObjets.Add((rang, teinte), mailles); aDetruire.AddRange(mailles);
            }
            var b = new Batiment();
            b.objet = Dresser(piece, racineDesObjets, ou, lacet, b, k => mailles[k], new[] { 0.09f, 0.022f, 0.005f }, false);
            b.objet.transform.localScale = Vector3.one * echelle;
            Objets.Add(b);
            return b;
        }

        GameObject Dresser(string nom, Transform parent, Vector3 ou, float lacet, Batiment b, Func<int, Mesh> maillage, float[] seuils, bool aLui)
        {
            var go = new GameObject(nom); go.transform.SetParent(parent, false);
            go.transform.SetPositionAndRotation(ou, Quaternion.Euler(0, lacet, 0));
            var lods = new LOD[KitDeMontagne.NIVEAUX];
            for (int k = 0; k < lods.Length; k++)
            {
                var m = maillage(k); if (aLui) aDetruire.Add(m);
                var enfant = new GameObject("Niveau " + k); enfant.transform.SetParent(go.transform, false);
                enfant.AddComponent<MeshFilter>().sharedMesh = m;
                var r = enfant.AddComponent<MeshRenderer>(); r.sharedMaterial = Bati; r.lightProbeUsage = LightProbeUsage.Off;
                b.rendus.Add(r);
                lods[k] = new LOD(seuils[k], new Renderer[] { r });
            }
            // De près, un toit est fait de bardeaux séparés que le soleil traverserait : l'ombre vient du niveau moyen, qui est
            // fermé, et coûte cinq fois moins.
            b.rendus[0].shadowCastingMode = ShadowCastingMode.Off;
            var ombre = new GameObject("Ombre"); ombre.transform.SetParent(go.transform, false);
            ombre.AddComponent<MeshFilter>().sharedMesh = b.rendus[1].GetComponent<MeshFilter>().sharedMesh;
            var o = ombre.AddComponent<MeshRenderer>(); o.sharedMaterial = Bati; o.shadowCastingMode = ShadowCastingMode.ShadowsOnly; o.lightProbeUsage = LightProbeUsage.Off;
            lods[0].renderers = new[] { b.rendus[0], o };
            var groupe = go.AddComponent<LODGroup>();
            groupe.fadeMode = LODFadeMode.CrossFade; groupe.animateCrossFading = false;
            for (int k = 0; k < lods.Length; k++) lods[k].fadeTransitionWidth = 0.12f;
            groupe.SetLODs(lods); groupe.RecalculateBounds();
            return go;
        }

        // Après un changement de la ville : ce qui abrite, ce qui s'ouvre au ciel.
        public void RefaireLeCiel(Vector2 coin, float largeur, int taille)
        {
            var abris = new List<Renderer>();
            foreach (var liste in new[] { Batiments, Objets }) foreach (var b in liste) if (b.rendus.Count > 1) abris.Add(b.rendus[1]);
            carte.Refaire(coin, largeur, taille, abris);
        }

        public void Vider()
        {
            foreach (var liste in new[] { Batiments, Objets }) { foreach (var b in liste) if (b.objet != null) Destroy(b.objet); liste.Clear(); }
        }

        Vector3 dernierOeil = new Vector3(float.MaxValue, 0, 0);
        void LateUpdate()
        {
            if (vue == null || Sol == null || Sol.Largeur <= 0) return;
            Vector3 oeil = vue.transform.position; Sol.Suivre(oeil);
            // Une caméra qui saute d'un lieu à l'autre voit tout de suite clair.
            Ambiance.Accommoder(carte.Ouverture(oeil), (oeil - dernierOeil).sqrMagnitude > 100 ? 0 : Time.unscaledDeltaTime); dernierOeil = oeil;
        }

        void OnDestroy()
        {
            Kit?.Dispose(); carte?.Dispose();
            foreach (var o in aDetruire) if (o != null) Destroy(o);
            if (!pret) return;
            QualitySettings.lodBias = biais;
            if (QualitySettings.renderPipeline == reglages.pipeline) QualitySettings.renderPipeline = precedent;
        }
    }
}
