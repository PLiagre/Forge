using System;
using System.Collections.Generic;
using Forge.Interface;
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
        public bool passager; // il n'est pas là pour durer : rien ne s'abrite dessous
        public bool aJour;    // une charpente, un échafaudage, un mur qui ne monte pas encore à hauteur d'homme : le regard passe
        public string ouvrage; public int lot = -1; // ce qu'il est pour le monde : une maison et son lot, la forteresse, l'enceinte ; nul pour le reste
        public string commun; // son nom, s'il est à tous : une église, la halle, un moulin ; nul pour le reste
        internal Renderer ombre;
        internal readonly List<Mesh> maillages = new List<Mesh>(3); // les siens, à rendre quand il disparaît
        internal Func<Assemblage.Fusion> detailler; internal Mesh detail; internal Assemblage.Fusion enCours; internal float rayon, seuil; // son maillage le plus fin, fait à l'approche, et la part de l'écran où il paraît
    }

    // La racine d'une ville de montagne : elle charge le kit, la lumière et le sol, dresse les bâtiments qu'on lui décrit, et
    // tient à jour la carte du ciel. Elle ne décide ni du plan ni d'aucun nombre du monde.
    public sealed class VilleDeMontagne : MonoBehaviour
    {
        public ReglagesDeMontagne reglages;
        public Camera vue;
        public int anneauxDuSol = 9;

        public Ambiance Ambiance { get; private set; }
        public SolDeMontagne Sol { get; private set; }
        public Foret Foret { get; private set; }
        public KitCharge Kit { get; private set; }
        public Material Bati { get; private set; }
        public Material BatiEnChantier { get; private set; } // le même, qui s'arrête à la hauteur où le chantier l'a mené
        public readonly List<Batiment> Batiments = new List<Batiment>();
        public readonly List<Batiment> Objets = new List<Batiment>();
        public readonly List<Emprise[]> Roulants = new List<Emprise[]>(); // ce qui roule dans ses rues : la place de chacune à cette image, puis dans les moments qui viennent ; on ne la traverse pas à pied

        // Le maillage le plus fin d'un bâtiment se fait quand la caméra approche, et se rend quand elle s'éloigne : une ville entière
        // tient en mémoire. Il ne paraît qu'à `SEUILS[0]`, bien après.
        const float APPROCHE = 1.5f, ELOIGNEMENT = 2.1f; const int EN_MEME_TEMPS = 4;
        static readonly float[] SEUILS = { 0.32f, 0.085f, 0.006f }, SEUILS_DU_SEMIS = { 0.62f, 0.17f, 0.045f };
        static readonly string[] BOIS = { "poutre", "rondins", "bois_clair", "fer", "toile", "couleurs" }, COUVERTURES = { "ardoise", "bardeaux", "chaume" };
        static readonly int MONTEE = Shader.PropertyToID("_Montee"), FEU = Shader.PropertyToID("_Feu");
        readonly List<Batiment> auFil = new List<Batiment>(), enFusion = new List<Batiment>(); int tour;

        CarteDuCiel carte; Transform racineDesMaisons, racineDesObjets; RenderPipelineAsset precedent; UniversalRenderPipelineAsset rendu; float biais; bool pret;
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
            rendu = Instantiate(reglages.pipeline); rendu.name = "Rendu de montagne"; aDetruire.Add(rendu); // une copie : la portée des ombres y suit la caméra
            QualitySettings.renderPipeline = rendu;
            biais = QualitySettings.lodBias; QualitySettings.lodBias = 1; // les seuils des niveaux de détail sont réglés pour un biais de 1
            Kit = new KitCharge(reglages.kit);
            Bati = new Material(reglages.shaderBati) { name = "Bâti de montagne", enableInstancing = true };
            Kit.Matieres.Remplir(Bati, "_BatiCouches");
            Bati.SetFloat("_RangDuVerre", Kit.Matieres.Indice("verre")); Bati.SetFloat("_RangDesCouleurs", Kit.Matieres.Indice("couleurs")); Bati.SetFloat("_RangDuChaume", Kit.Matieres.Indice("chaume"));
            Bati.SetFloat("_RangDuRemplage", Kit.Matieres.Indice("moellons")); aDetruire.Add(Bati);
            var groupes = new float[32]; for (int i = 0; i < Kit.Matieres.couches.Length; i++) { string id = Kit.Matieres.couches[i].id; groupes[i] = Array.IndexOf(COUVERTURES, id) >= 0 ? 2 : Array.IndexOf(BOIS, id) >= 0 ? 1 : 0; }
            Shader.SetGlobalFloatArray("_BatiGroupes", groupes);
            // Chacun de ses bâtiments a ses hauteurs à lui et se dessine seul : par lots d'instances, le fondu d'un niveau de détail servirait aussi au
            // suivant, et l'on verrait à travers les deux.
            BatiEnChantier = new Material(Bati) { name = "Bâti en chantier", enableInstancing = false }; Kit.Matieres.Remplir(BatiEnChantier, "_BatiCouches"); BatiEnChantier.EnableKeyword("_CHANTIER"); BatiEnChantier.SetFloat("_Faces", (float)CullMode.Off); aDetruire.Add(BatiEnChantier);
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
        // `auFil` : son maillage le plus fin attend que la caméra approche.
        public Batiment Elever(MaisonComposee m, float4 sol, Vector3 ou, float lacet, string nom, bool auFil = false)
        {
            var b = new Batiment { maison = m };
            Assemblage.Fusion Fusion(int k) => Assemblage.Commencer(Kit, m.poses, k, m.teintes, m.gauchissement, sol, m.emprise, m.hasard, nom + " " + k);
            Mesh moyen = null;
            b.objet = Dresser(nom, racineDesMaisons, ou, lacet, b, k => !auFil || k == 2 ? Fusion(k).Achever() : moyen != null ? moyen : moyen = Fusion(1).Achever(), SEUILS, true);
            if (auFil) { b.detailler = () => Fusion(0); b.seuil = SEUILS[0]; b.rayon = b.objet.GetComponent<LODGroup>().size / 2; this.auFil.Add(b); }
            Batiments.Add(b);
            return b;
        }
        public Batiment Elever(FicheDeMaison fiche, Vector3 ou, float lacet, string nom, bool auFil) => Elever(CompositionDeMaison.Composer(Kit, fiche), fiche.sol, ou, lacet, nom, auFil);

        // Un bâtiment qui monte : il ne se voit que jusqu'à la hauteur que lui donne `Monter`.
        public void MettreEnChantier(Batiment b)
        {
            b.passager = true; foreach (var r in b.rendus) r.sharedMaterial = BatiEnChantier; b.ombre.sharedMaterial = BatiEnChantier; Monter(b, new Vector4(-1e5f, -1e5f, -1e5f, 0));
        }

        // Peint un bâtiment de la teinte d'une vue du plan, par le rang de son mot ; −1 lui rend ses matières. Ce qui monte ou brûle garde les siennes.
        public void Peindre(Batiment b, int mot)
        {
            if (b.passager || b.rendus[0].sharedMaterial == BatiEnChantier) return; if (mot >= 0 && peints.Count == 0) foreach (var teinte in SocleInterface.TeintesDuPlan)
                { var m = new Material(Bati) { name = "Bâti peint" }; Kit.Matieres.Remplir(m, "_BatiCouches"); Color c = teinte.linear; m.SetVector("_Vue", new Vector4(c.r, c.g, c.b, 1)); peints.Add(m); aDetruire.Add(m); }
            var voulu = mot < 0 ? Bati : peints[mot]; if (b.rendus[0].sharedMaterial != voulu) foreach (var r in b.rendus) r.sharedMaterial = voulu;
        }
        readonly List<Material> peints = new List<Material>();
        // La ville en maquette, de 0 à 1.
        public static float Maquette { set => Shader.SetGlobalFloat(MAQUETTE, value); }
        static readonly int MAQUETTE = Shader.PropertyToID("_MontMaquette");

        // Les altitudes où s'arrêtent ses murs, son bois et sa couverture ; w vaut 1 si ses murs sont pleins. `feu`, de ce qui brûle ou a
        // brûlé : de combien ce haut est rompu, la suie, la braise, les flammes qu'on voit au-dedans, ou l'âge, en négatif.
        MaterialPropertyBlock hauteurs;
        public void Monter(Batiment b, Vector4 montee, Vector4 feu = default)
        {
            hauteurs ??= new MaterialPropertyBlock(); hauteurs.SetVector(MONTEE, montee); hauteurs.SetVector(FEU, feu); foreach (var r in b.rendus) r.SetPropertyBlock(hauteurs); b.ombre.SetPropertyBlock(hauteurs);
        }

        // Un morceau de clôtures : rien de haut ni de large, il disparaît tôt et ne compte pas parmi les bâtiments.
        public Batiment Border(MaisonComposee m, Vector3 ou, string nom)
        {
            var b = new Batiment { maison = m };
            b.objet = Dresser(nom, racineDesObjets, ou, 0, b, k => Assemblage.Fondre(Kit, m.poses, k, m.teintes, m.gauchissement, new float4(-0.3f), m.emprise, m.hasard, nom + " " + k), new[] { 0.9f, 0.34f, 0.13f }, true);
            Objets.Add(b); return b;
        }

        // Un carreau de petits objets, chacun sur son propre sol. Il disparaît tôt ; son maillage le plus fin se fait à l'approche. `cote` :
        // le sien, qui règle seul de quelle distance on le voit, qu'il porte dix choses ou une. `seuils` : ceux de ses niveaux, s'il se voit de plus loin.
        public Batiment Semer(MaisonComposee m, Vector3 ou, string nom, float cote, float[] seuils = null)
        {
            seuils ??= SEUILS_DU_SEMIS; var b = new Batiment { maison = m, seuil = seuils[0] }; Mesh moyen = null;
            Assemblage.Fusion Fusion(int k) => Assemblage.Commencer(Kit, m.poses, k, m.teintes, m.gauchissement, float4.zero, m.emprise, m.hasard, nom + " " + k, true);
            b.objet = Dresser(nom, racineDesObjets, ou, 0, b, k => k == 2 ? Fusion(k).Achever() : moyen != null ? moyen : moyen = Fusion(1).Achever(), seuils, true);
            var groupe = b.objet.GetComponent<LODGroup>(); groupe.size = Mathf.Max(groupe.size, cote); b.detailler = () => Fusion(0); b.rayon = groupe.size / 2; auFil.Add(b); Objets.Add(b); return b;
        }

        // Fait et défait les maillages fins autour de l'œil : quelques-uns à la fois, sur les fils de travail.
        void Detailler(Vector3 oeil, float champ)
        {
            for (int i = enFusion.Count - 1; i >= 0; i--)
            {
                var b = enFusion[i]; if (!b.enCours.Prete) continue;
                b.detail = b.enCours.Achever(); b.enCours = null; enFusion.RemoveAt(i);
                if (b.objet == null) { Destroy(b.detail); b.detail = null; } else b.rendus[0].GetComponent<MeshFilter>().sharedMesh = b.detail;
                break; // un seul par image monte à la carte graphique
            }
            float portee = 1 / (2 * Mathf.Tan(champ * Mathf.Deg2Rad / 2));
            for (int n = Mathf.Min(auFil.Count, 128); n > 0; n--)
            {
                var b = auFil[tour = (tour + 1) % auFil.Count]; if (b.objet == null || b.enCours != null) continue;
                float d = Vector3.Distance(oeil, b.objet.transform.position) - b.rayon, seuil = b.rayon * 2 * portee / b.seuil;
                if (b.detail == null && d < seuil * APPROCHE && enFusion.Count < EN_MEME_TEMPS) { b.enCours = b.detailler(); enFusion.Add(b); }
                else if (b.detail != null && d > seuil * ELOIGNEMENT) { b.rendus[0].GetComponent<MeshFilter>().sharedMesh = b.rendus[1].GetComponent<MeshFilter>().sharedMesh; Destroy(b.detail); b.detail = null; }
            }
        }

        // Tout de suite, tout ce que l'œil verra de près : pour une photographie, ou une caméra qui saute d'un lieu à l'autre.
        public void DetaillerIci(Vector3 oeil, float champ)
        {
            float portee = 1 / (2 * Mathf.Tan(champ * Mathf.Deg2Rad / 2));
            foreach (var b in auFil)
            {
                if (b.objet == null || b.detail != null || Vector3.Distance(oeil, b.objet.transform.position) - b.rayon > b.rayon * 2 * portee / b.seuil) continue;
                if (b.enCours != null) { enFusion.Remove(b); } else b.enCours = b.detailler();
                b.detail = b.enCours.Achever(); b.enCours = null; b.rendus[0].GetComponent<MeshFilter>().sharedMesh = b.detail;
            }
        }

        // Les maillages d'une pièce du kit prise seule. Deux objets de même pièce et de même teinte les partagent.
        public Mesh[] MaillagesDUnObjet(string piece, uint graine = 1)
        {
            int rang = Kit.Rang(piece); uint teinte = graine % 7; if (maillagesDesObjets.TryGetValue((rang, teinte), out var mailles)) return mailles;
            var poses = new List<Pose> { new Pose { piece = rang, echelle = new float3(1) } }; var teintes = CompositionDeMaison.TeinterUnObjet(Kit.Matieres, teinte + 11); mailles = new Mesh[KitDeMontagne.NIVEAUX];
            for (int k = 0; k < mailles.Length; k++) mailles[k] = Assemblage.Fondre(Kit, poses, k, teintes, new Gauchissement { faite = new float2(0, 1), sommet = 1 }, float4.zero, new float4(-1, -1, 1, 1), (byte)(teinte * 31), piece + " " + k);
            maillagesDesObjets.Add((rang, teinte), mailles); aDetruire.AddRange(mailles); return mailles;
        }

        // Un objet du kit posé seul : un puits, une charrette, un tonneau.
        public Batiment Disposer(string piece, Vector3 ou, float lacet, uint graine = 1, float echelle = 1)
        {
            var mailles = MaillagesDUnObjet(piece, graine);
            var b = new Batiment();
            b.objet = Dresser(piece, racineDesObjets, ou, lacet, b, k => mailles[k], new[] { 0.09f, 0.022f, 0.005f }, false);
            b.objet.transform.localScale = Vector3.one * echelle;
            Objets.Add(b);
            return b;
        }

        // Un objet du kit qui bouge : il emporte sa patine avec lui, et ne compte pas parmi ceux de la ville. Qui le demande le déplace et le détruit.
        public Transform Mouvoir(string piece, Transform parent, uint graine = 1)
        {
            var mailles = MaillagesDUnObjet(piece, graine); var b = new Batiment(); b.objet = Dresser(piece, parent, Vector3.zero, 0, b, k => mailles[k], new[] { 0.09f, 0.022f, 0.005f }, false); foreach (var r in b.rendus) r.sharedMaterial = QuiBouge; b.ombre.sharedMaterial = QuiBouge; return b.objet.transform;
        }
        // La matière du kit, pour ce qui bouge : sa patine tient à l'objet, pas au lieu.
        public Material QuiBouge { get { if (quiBouge == null) { quiBouge = new Material(Bati) { name = "Bâti qui bouge", enableInstancing = false }; Kit.Matieres.Remplir(quiBouge, "_BatiCouches"); quiBouge.EnableKeyword("_ROULE"); aDetruire.Add(quiBouge); } return quiBouge; } }
        Material quiBouge;

        GameObject Dresser(string nom, Transform parent, Vector3 ou, float lacet, Batiment b, Func<int, Mesh> maillage, float[] seuils, bool aLui)
        {
            var go = new GameObject(nom); go.transform.SetParent(parent, false);
            go.transform.SetPositionAndRotation(ou, Quaternion.Euler(0, lacet, 0));
            var lods = new LOD[KitDeMontagne.NIVEAUX];
            for (int k = 0; k < lods.Length; k++)
            {
                var m = maillage(k); if (aLui && !b.maillages.Contains(m)) b.maillages.Add(m);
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
            lods[0].renderers = new[] { b.rendus[0], o }; b.ombre = o;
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
            foreach (var liste in new[] { Batiments, Objets }) foreach (var b in liste) if (b.rendus.Count > 1 && !b.passager) abris.Add(b.rendus[1]);
            carte.Refaire(coin, largeur, taille, abris);
        }

        public void Vider()
        {
            foreach (var liste in new[] { Batiments, Objets }) { foreach (var b in liste) Raser(b); liste.Clear(); }
            auFil.Clear();
        }

        void Raser(Batiment b)
        {
            if (b.enCours != null) { Destroy(b.enCours.Achever()); b.enCours = null; enFusion.Remove(b); }
            if (b.detail != null) { Destroy(b.detail); b.detail = null; }
            foreach (var m in b.maillages) Destroy(m); b.maillages.Clear();
            if (b.objet != null) Destroy(b.objet);
        }

        // Retire un bâtiment : il a changé de niveau, ou un autre prend sa place.
        public void Retirer(Batiment b) { Raser(b); Batiments.Remove(b); Objets.Remove(b); auFil.Remove(b); }

        Vector3 dernierOeil = new Vector3(float.MaxValue, 0, 0);
        void LateUpdate()
        {
            if (vue == null || Sol == null || Sol.Largeur <= 0) return;
            Vector3 oeil = vue.transform.position; Sol.Suivre(oeil); if (auFil.Count > 0) Detailler(oeil, vue.fieldOfView);
            // À hauteur d'homme, des ombres fines sur une rue ; d'une hauteur, des ombres jusqu'au bout de la ville.
            rendu.shadowDistance = Mathf.Clamp(120 + (oeil.y - Sol.Hauteur(oeil.x, oeil.z)) * 8, 150, 1000);
            // Une caméra qui saute d'un lieu à l'autre voit tout de suite clair.
            Ambiance.Accommoder(carte.Ouverture(oeil), (oeil - dernierOeil).sqrMagnitude > 100 ? 0 : Time.unscaledDeltaTime); dernierOeil = oeil;
        }

        void OnDestroy()
        {
            Vider(); Kit?.Dispose(); carte?.Dispose();
            if (pret)
            {
                QualitySettings.lodBias = biais;
                if (QualitySettings.renderPipeline == rendu) QualitySettings.renderPipeline = precedent;
            }
            foreach (var o in aDetruire) if (o != null) Destroy(o);
        }
    }
}
