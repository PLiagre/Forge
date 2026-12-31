using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Forge.Montagne
{
    // Range les pièces de Blender, les textures et les shaders de la ville de montagne dans les assets que le jeu lit :
    //   Unity -batchmode -quit -projectPath 3d/unity -executeMethod Forge.Montagne.FabriqueDeMontagne.Tout
    // À relancer quand le kit gagne ou perd une pièce. Rejouée sans changement, elle ne modifie rien.
    public static class FabriqueDeMontagne
    {
        public const string RACINE = "Assets/ForgeLocal3D/Montagne/", KIT = RACINE + "Reglages/Kit.asset", REGLAGES = RACINE + "Reglages/Reglages.asset", ARBRES = RACINE + "Reglages/Arbres.asset", ROCHES = RACINE + "Reglages/Roches.asset";
        const string PIPELINE = RACINE + "Reglages/Pipeline.asset", RENDU = RACINE + "Reglages/Rendu.asset", IMAGE = RACINE + "Reglages/Image.asset";
        public const string SCENE_DE_LA_RUE = RACINE + "Scenes/Forge_Montagne_Rue.unity", SCENE_DU_KIT = RACINE + "Scenes/Forge_Montagne_Kit.unity", SCENE_DE_LA_CITE = RACINE + "Scenes/" + CiteDeMontagne.SCENE + ".unity", QUALITE = "Montagne";

        [Serializable] sealed class FicheDePiece { public string famille; public int travees; public int[] triangles; public float[] bas, haut; }

        [MenuItem("Forge/Montagne/Tout refaire")]
        public static void Tout()
        {
            Directory.CreateDirectory(RACINE + "Reglages"); Directory.CreateDirectory(RACINE + "Scenes");
            AssetDatabase.Refresh();
            FaireLeKit(); FaireLesArbres(); FaireLesRoches(); FaireLesReglages(); FaireUneScene<RueDEssai>(SCENE_DE_LA_RUE, "Rue étalon"); FaireUneScene<KitDEssai>(SCENE_DU_KIT, "Planche du kit"); FaireUneScene<CiteDeMontagne>(SCENE_DE_LA_CITE, "Cité"); InscrireAuBuild();
            AssetDatabase.SaveAssets();
            Debug.Log("MONTAGNE : kit, réglages et scène faits");
        }

        // Le build n'embarque que les variantes de shaders dont un niveau de qualité a besoin : le rendu de la montagne a donc le sien,
        // le dernier, que personne ne choisit. La scène suit celles qui y sont déjà : la première du build ne change pas.
        public static void InscrireAuBuild()
        {
            foreach (string scene in new[] { SCENE_DE_LA_RUE, SCENE_DU_KIT, SCENE_DE_LA_CITE })
                if (EditorBuildSettings.scenes.All(s => s.path != scene)) EditorBuildSettings.scenes = EditorBuildSettings.scenes.Append(new EditorBuildSettingsScene(scene, true)).ToArray();
            var so = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/QualitySettings.asset")[0]);
            var niveaux = so.FindProperty("m_QualitySettings"); int n = niveaux.arraySize;
            for (int i = 0; i < n; i++) if (niveaux.GetArrayElementAtIndex(i).FindPropertyRelative("name").stringValue == QUALITE) return;
            niveaux.InsertArrayElementAtIndex(n - 1); // une copie du dernier niveau, puis le nôtre après lui
            var q = niveaux.GetArrayElementAtIndex(n);
            q.FindPropertyRelative("name").stringValue = QUALITE;
            q.FindPropertyRelative("customRenderPipeline").objectReferenceValue = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(PIPELINE);
            so.ApplyModifiedPropertiesWithoutUndo();
        }

        static T Asset<T>(string chemin) where T : ScriptableObject
        {
            var a = AssetDatabase.LoadAssetAtPath<T>(chemin);
            if (a == null) { a = ScriptableObject.CreateInstance<T>(); AssetDatabase.CreateAsset(a, chemin); }
            return a;
        }
        const string SOLDATS = "Assets/ForgeLocal3D/Bataille/Corps/"; // une ville assiégée emprunte ses guetteurs aux batailles
        static T Lire<T>(string chemin) where T : UnityEngine.Object =>
            AssetDatabase.LoadAssetAtPath<T>(RACINE + chemin) ?? throw new FileNotFoundException("asset absent : " + RACINE + chemin);

        public static void FaireLeKit()
        {
            var fiches = LireLesFiches(out string[] couches);
            var matieres = Lire<MatieresDeMontagne>("Matieres/Bati.matieres");
            if (!couches.SequenceEqual(matieres.couches.Select(c => c.id)))
                throw new InvalidOperationException("les pièces et les matières ne sont pas du même tableau : refaire le kit (3d/local3d/montagne/fabriquer.py)");
            var maillages = new Dictionary<string, Mesh>(StringComparer.Ordinal);
            foreach (string famille in fiches.Values.Select(f => f.famille).Distinct())
                foreach (var m in AssetDatabase.LoadAllAssetsAtPath(RACINE + "Modeles/" + famille + ".fbx").OfType<Mesh>()) maillages.Add(m.name, m);
            var kit = Asset<KitDeMontagne>(KIT);
            kit.bati = matieres;
            kit.pieces = fiches.OrderBy(p => p.Key, StringComparer.Ordinal).Select(p =>
            {
                var piece = new KitDeMontagne.Piece { nom = p.Key, travees = p.Value.travees, maillages = new Mesh[KitDeMontagne.NIVEAUX] };
                for (int k = 0; k < KitDeMontagne.NIVEAUX; k++)
                    if (p.Value.triangles[k] > 0)
                    {
                        if (!maillages.TryGetValue(p.Key + "_LOD" + k, out piece.maillages[k])) throw new InvalidOperationException("maillage absent : " + p.Key + "_LOD" + k);
                        if (piece.maillages[k].triangles.Length / 3 != p.Value.triangles[k]) throw new InvalidOperationException(p.Key + "_LOD" + k + " : " + piece.maillages[k].triangles.Length / 3 + " triangles au lieu de " + p.Value.triangles[k]);
                    }
                // La fiche est dans le repère de Blender : y vers le fond, z vers le haut.
                piece.bas = new Vector3(p.Value.bas[0], p.Value.bas[2], p.Value.bas[1]); piece.haut = new Vector3(p.Value.haut[0], p.Value.haut[2], p.Value.haut[1]);
                return piece;
            }).ToArray();
            EditorUtility.SetDirty(kit);
            Debug.Log("MONTAGNE : " + kit.pieces.Length + " pièces au kit");
        }

        public static void FaireLesArbres()
        {
            var racine = (Dictionary<string, object>)Forge.Pont.LecteurJson.LireObjet(File.ReadAllText(RACINE + "Modeles/arbres.json"))["arbres"];
            var maillages = AssetDatabase.LoadAllAssetsAtPath(RACINE + "Modeles/arbres.fbx").OfType<Mesh>().ToDictionary(m => m.name, StringComparer.Ordinal);
            var arbres = Asset<ArbresDeMontagne>(ARBRES);
            arbres.essences = racine.OrderBy(p => p.Key, StringComparer.Ordinal).Select(p =>
            {
                var f = (Dictionary<string, object>)p.Value; int[] triangles = ((List<object>)f["triangles"]).Select(v => (int)(double)v).ToArray();
                var niveaux = new Mesh[2];
                for (int k = 0; k < 2; k++)
                {
                    if (!maillages.TryGetValue(p.Key + "_LOD" + k, out niveaux[k])) throw new InvalidOperationException("arbre absent : " + p.Key + "_LOD" + k);
                    if (niveaux[k].triangles.Length / 3 != triangles[k]) throw new InvalidOperationException(p.Key + "_LOD" + k + " : " + niveaux[k].triangles.Length / 3 + " triangles au lieu de " + triangles[k]);
                }
                return new ArbresDeMontagne.Essence { nom = p.Key, proche = niveaux[0], moyen = niveaux[1], bas = niveaux[0].bounds.min, haut = niveaux[0].bounds.max };
            }).ToArray();
            if (arbres.essences.Length == 0 || arbres.essences.Length > ArbresDeMontagne.ESSENCES_MAX) throw new InvalidOperationException("arbres : " + arbres.essences.Length + " essences");
            arbres.planche = Lire<Texture2D>("Textures/arbres_c.png"); arbres.relief = Lire<Texture2D>("Textures/arbres_n.png");
            EditorUtility.SetDirty(arbres);
            Debug.Log("MONTAGNE : " + arbres.essences.Length + " arbres");
        }

        public static void FaireLesRoches()
        {
            var fiches = (Dictionary<string, object>)Forge.Pont.LecteurJson.LireObjet(File.ReadAllText(RACINE + "Modeles/roches.json"))["roches"];
            var maillages = AssetDatabase.LoadAllAssetsAtPath(RACINE + "Modeles/roches.fbx").OfType<Mesh>().ToDictionary(m => m.name, StringComparer.Ordinal); var roches = Asset<RochesDeMontagne>(ROCHES);
            roches.roches = fiches.OrderBy(p => p.Key, StringComparer.Ordinal).Select(p =>
            {
                var f = (Dictionary<string, object>)p.Value; int[] triangles = ((List<object>)f["triangles"]).Select(v => (int)(double)v).ToArray(); var niveaux = new Mesh[triangles.Length];
                for (int k = 0; k < niveaux.Length; k++)
                {
                    if (!maillages.TryGetValue(p.Key + "_LOD" + k, out niveaux[k])) throw new InvalidOperationException("rocher absent : " + p.Key + "_LOD" + k);
                    if (niveaux[k].triangles.Length / 3 != triangles[k]) throw new InvalidOperationException(p.Key + "_LOD" + k + " : " + niveaux[k].triangles.Length / 3 + " triangles au lieu de " + triangles[k]);
                }
                return new RochesDeMontagne.Roche { nom = p.Key, eclat = (string)f["genre"] == "eclat", taille = niveaux[0].bounds.size, maillages = niveaux };
            }).ToArray();
            EditorUtility.SetDirty(roches);
            Debug.Log("MONTAGNE : " + roches.roches.Length + " rochers");
        }

        // `kit.json` nomme ses pièces par des clés, que JsonUtility ne sait pas lire : on passe par le lecteur du pont.
        static Dictionary<string, FicheDePiece> LireLesFiches(out string[] couches)
        {
            var racine = Forge.Pont.LecteurJson.LireObjet(File.ReadAllText(RACINE + "Modeles/kit.json"));
            couches = ((List<object>)racine["couches"]).Cast<string>().ToArray();
            float[] Trois(object o) => ((List<object>)o).Select(v => (float)(double)v).ToArray();
            var fiches = new Dictionary<string, FicheDePiece>(StringComparer.Ordinal);
            foreach (var p in (Dictionary<string, object>)racine["pieces"])
            {
                var f = (Dictionary<string, object>)p.Value;
                fiches.Add(p.Key, new FicheDePiece { famille = (string)f["famille"], travees = (int)(double)f["travees"], triangles = Trois(f["triangles"]).Select(v => (int)v).ToArray(), bas = Trois(f["bas"]), haut = Trois(f["haut"]) });
            }
            return fiches;
        }

        public static void FaireLesReglages()
        {
            var r = Asset<ReglagesDeMontagne>(REGLAGES);
            r.kit = AssetDatabase.LoadAssetAtPath<KitDeMontagne>(KIT);
            r.sol = Lire<MatieresDeMontagne>("Matieres/Sol.matieres");
            r.arbres = AssetDatabase.LoadAssetAtPath<ArbresDeMontagne>(ARBRES); r.roches = AssetDatabase.LoadAssetAtPath<RochesDeMontagne>(ROCHES); r.shaderRoche = Lire<Shader>("Shaders/Roche.shader"); r.shaderHerbeHaute = Lire<Shader>("Shaders/HerbeHaute.shader"); r.shaderTrait = Lire<Shader>("Shaders/Trait.shader");
            r.shaderFumee = Lire<Shader>("Shaders/Fumee.shader"); r.shaderFlamme = Lire<Shader>("Shaders/Flamme.shader"); r.shaderBrasier = Lire<Shader>("Shaders/Brasier.shader"); r.shaderPoussiere = Lire<Shader>("Shaders/Poussiere.shader"); r.shaderFracas = Lire<Shader>("Destruction/EffetDestruction.shader"); r.shaderGens = Lire<Shader>("Shaders/Gens.shader"); r.shaderAccessoires = Lire<Shader>("Shaders/Accessoires.shader");
            r.corps = PeupleDeLaCite.CORPS.Select(id => Lire<CorpsDeMontagne>("Corps/" + id + ".corps")).ToArray(); r.gardes = GuetteursDeLaCite.CORPS.Select(id => AssetDatabase.LoadAssetAtPath<CorpsDeMontagne>(SOLDATS + id + ".corps") ?? throw new FileNotFoundException("asset absent : " + SOLDATS + id)).ToArray();
            r.shaderArbre = Lire<Shader>("Shaders/Arbre.shader"); r.shaderArbreLoin = Lire<Shader>("Shaders/ArbreLoin.shader"); r.shaderHerbe = Lire<Shader>("Shaders/Herbe.shader");
            r.shaderBati = Lire<Shader>("Shaders/Bati.shader"); r.shaderSol = Lire<Shader>("Shaders/Sol.shader"); r.shaderCiel = Lire<Shader>("Shaders/Ciel.shader");
            r.shaderHauteur = Lire<Shader>("Shaders/Hauteur.shader"); r.shaderOuverture = Lire<Shader>("Shaders/Ouverture.shader"); r.shaderLointain = Lire<Shader>("Shaders/Lointain.shader"); r.shaderEau = Lire<Shader>("Shaders/Eau.shader");
            r.lointain = Lire<Texture2D>("Textures/lointain.png");
            r.cielHiver = Lire<Texture2D>("Textures/ciel_hiver.jpg"); r.cielAutomne = Lire<Texture2D>("Textures/ciel_automne.jpg"); r.ciels = Lire<TextAsset>("Textures/ciels.json");
            r.pipeline = FaireLePipeline(); r.image = FaireLImage();
            EditorUtility.SetDirty(r);
        }

        static UniversalRenderPipelineAsset FaireLePipeline()
        {
            var rendu = AssetDatabase.LoadAssetAtPath<UniversalRendererData>(RENDU);
            if (rendu == null)
            {
                rendu = ScriptableObject.CreateInstance<UniversalRendererData>();
                AssetDatabase.CreateAsset(rendu, RENDU);
                ResourceReloader.ReloadAllNullIn(rendu, UniversalRenderPipelineAsset.packagePath);
            }
            // Sans ces données, URP saute tout le post-traitement sans rien dire : ni pellicule, ni anticrénelage temporel.
            if (rendu.postProcessData == null) rendu.postProcessData = AssetDatabase.LoadAssetAtPath<PostProcessData>(UniversalRenderPipelineAsset.packagePath + "/Runtime/Data/PostProcessData.asset") ?? throw new FileNotFoundException("données de post-traitement d'URP");
            rendu.renderingMode = RenderingMode.ForwardPlus; rendu.depthPrimingMode = DepthPrimingMode.Disabled; rendu.copyDepthMode = CopyDepthMode.AfterOpaques;
            var occlusion = Fonction<ScreenSpaceAmbientOcclusion>(rendu, "Contacts");
            var so = new SerializedObject(occlusion); var s = so.FindProperty("m_Settings");
            s.FindPropertyRelative("AOMethod").enumValueIndex = 0; s.FindPropertyRelative("Downsample").boolValue = false; s.FindPropertyRelative("AfterOpaque").boolValue = false;
            s.FindPropertyRelative("Source").enumValueIndex = 1; s.FindPropertyRelative("Intensity").floatValue = 1.15f; s.FindPropertyRelative("DirectLightingStrength").floatValue = 0.15f;
            s.FindPropertyRelative("Radius").floatValue = 0.55f; s.FindPropertyRelative("Samples").enumValueIndex = 1; s.FindPropertyRelative("BlurQuality").enumValueIndex = 0; s.FindPropertyRelative("Falloff").floatValue = 120;
            so.ApplyModifiedPropertiesWithoutUndo();
            Fonction<BrumeDeMontagne>(rendu, "Brume").shader = Lire<Shader>("Shaders/Brume.shader");
            EditorUtility.SetDirty(rendu);

            var p = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(PIPELINE);
            if (p == null) { p = UniversalRenderPipelineAsset.Create(rendu); AssetDatabase.CreateAsset(p, PIPELINE); }
            p.supportsHDR = true; p.msaaSampleCount = 1; p.renderScale = 1; p.supportsCameraDepthTexture = true; p.supportsCameraOpaqueTexture = false; p.useSRPBatcher = true;
            p.shadowDistance = 170; p.shadowCascadeCount = 4; p.cascade4Split = new Vector3(0.07f, 0.2f, 0.47f); p.mainLightShadowmapResolution = 4096; p.shadowDepthBias = 0.6f; p.shadowNormalBias = 0.5f;
            p.colorGradingMode = ColorGradingMode.HighDynamicRange; p.colorGradingLutSize = 32;
            var q = new SerializedObject(p);
            q.FindProperty("m_SoftShadowsSupported").boolValue = true; q.FindProperty("m_AdditionalLightsRenderingMode").intValue = 1; q.FindProperty("m_AdditionalLightShadowsSupported").boolValue = false;
            q.FindProperty("m_MainLightShadowsSupported").boolValue = true; q.FindProperty("m_EnableLODCrossFade").boolValue = true; q.FindProperty("m_HDRColorBufferPrecision").intValue = 1;
            q.ApplyModifiedPropertiesWithoutUndo();
            EditorUtility.SetDirty(p);
            return p;
        }

        static T Fonction<T>(UniversalRendererData rendu, string nom) where T : ScriptableRendererFeature
        {
            var f = rendu.rendererFeatures.OfType<T>().FirstOrDefault();
            if (f != null) return f;
            f = ScriptableObject.CreateInstance<T>(); f.name = nom;
            AssetDatabase.AddObjectToAsset(f, rendu);
            rendu.rendererFeatures.Add(f);
            AssetDatabase.TryGetGUIDAndLocalFileIdentifier(f, out string _, out long id);
            var so = new SerializedObject(rendu); var carte = so.FindProperty("m_RendererFeatureMap");
            carte.arraySize = rendu.rendererFeatures.Count; carte.GetArrayElementAtIndex(carte.arraySize - 1).longValue = id;
            so.ApplyModifiedPropertiesWithoutUndo();
            return f;
        }

        // La pellicule : un tirage doux, un halo discret autour des feux, des bords à peine assombris.
        static VolumeProfile FaireLImage()
        {
            var v = AssetDatabase.LoadAssetAtPath<VolumeProfile>(IMAGE);
            if (v == null) { v = ScriptableObject.CreateInstance<VolumeProfile>(); AssetDatabase.CreateAsset(v, IMAGE); }
            T Reglage<T>() where T : VolumeComponent
            {
                if (v.TryGet(out T c)) return c;
                c = v.Add<T>(false); c.name = typeof(T).Name; AssetDatabase.AddObjectToAsset(c, v); return c;
            }
            Reglage<Tonemapping>().mode.Override(TonemappingMode.ACES);
            var b = Reglage<Bloom>(); b.threshold.Override(1.1f); b.intensity.Override(0.28f); b.scatter.Override(0.66f); b.highQualityFiltering.Override(true);
            var g = Reglage<Vignette>(); g.intensity.Override(0.24f); g.smoothness.Override(0.45f);
            Reglage<ColorAdjustments>().postExposure.Override(0); Reglage<WhiteBalance>().temperature.Override(0);
            var s = Reglage<SplitToning>(); s.shadows.Override(new Color(0.46f, 0.49f, 0.54f)); s.highlights.Override(new Color(0.53f, 0.505f, 0.47f)); s.balance.Override(-10);
            EditorUtility.SetDirty(v);
            return v;
        }

        // Une scène de la montagne : une caméra, la ville, et le script qui la bâtit au lancement.
        static void FaireUneScene<T>(string chemin, string nom) where T : MonoBehaviour
        {
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var camera = new GameObject("Caméra") { tag = "MainCamera" }.AddComponent<Camera>();
            camera.gameObject.AddComponent<AudioListener>(); camera.fieldOfView = 55;
            var ville = new GameObject(nom).AddComponent<VilleDeMontagne>();
            ville.reglages = AssetDatabase.LoadAssetAtPath<ReglagesDeMontagne>(REGLAGES); ville.vue = camera;
            ville.gameObject.AddComponent<T>();
            camera.gameObject.AddComponent<PromeneurDeMontagne>().ville = ville;
            if (typeof(T) == typeof(CiteDeMontagne)) { ville.gameObject.AddComponent<PosteDeLaCite>(); camera.gameObject.AddComponent<CameraDeLaCite>().ville = ville; }
            EditorSceneManager.SaveScene(scene, chemin);
        }
    }

    // Les réglages d'import de ce qui vient de Blender et des photographies, appliqués à chaque import.
    sealed class ImportDeMontagne : AssetPostprocessor
    {
        void OnPreprocessModel()
        {
            if (!assetPath.StartsWith(FabriqueDeMontagne.RACINE + "Modeles/", StringComparison.Ordinal)) return;
            var m = (ModelImporter)assetImporter;
            m.materialImportMode = ModelImporterMaterialImportMode.None; m.animationType = ModelImporterAnimationType.None; m.importAnimation = false; m.importCameras = false; m.importLights = false;
            m.importBlendShapes = false; m.isReadable = true; m.meshCompression = ModelImporterMeshCompression.Off; m.meshOptimizationFlags = MeshOptimizationFlags.Everything;
            m.importNormals = ModelImporterNormals.Import; m.importTangents = ModelImporterTangents.None; m.indexFormat = ModelImporterIndexFormat.UInt32; m.addCollider = false; m.useFileScale = true;
        }

        void OnPreprocessTexture()
        {
            var t = (TextureImporter)assetImporter;
            if (assetPath.StartsWith(FabriqueDeMontagne.RACINE + "Textures/arbres_", StringComparison.Ordinal))
            {
                bool couleur = assetPath.EndsWith("_c.png", StringComparison.Ordinal);
                t.textureShape = TextureImporterShape.Texture2D; t.sRGBTexture = couleur; t.mipmapEnabled = true; t.maxTextureSize = 4096; t.wrapMode = TextureWrapMode.Clamp; t.filterMode = FilterMode.Trilinear; t.anisoLevel = 4;
                t.textureCompression = TextureImporterCompression.CompressedHQ; t.alphaSource = couleur ? TextureImporterAlphaSource.FromInput : TextureImporterAlphaSource.None; t.alphaIsTransparency = false;
                t.mipMapsPreserveCoverage = couleur; t.alphaTestReferenceValue = 0.42f;
                return;
            }
            if (assetPath == FabriqueDeMontagne.RACINE + "Textures/lointain.png")
            {
                // Des hauteurs, pas une image : seize bits, lues telles quelles par le jeu.
                t.textureType = TextureImporterType.Default; t.textureShape = TextureImporterShape.Texture2D; t.sRGBTexture = false; t.isReadable = true; t.mipmapEnabled = false; t.npotScale = TextureImporterNPOTScale.None; t.wrapMode = TextureWrapMode.Clamp; t.filterMode = FilterMode.Bilinear;
                var p = t.GetDefaultPlatformTextureSettings(); p.maxTextureSize = 2048; p.format = TextureImporterFormat.R16; p.textureCompression = TextureImporterCompression.Uncompressed; t.SetPlatformTextureSettings(p);
                return;
            }
            if (!assetPath.StartsWith(FabriqueDeMontagne.RACINE + "Textures/ciel_", StringComparison.Ordinal)) return;
            t.textureShape = TextureImporterShape.Texture2D; t.sRGBTexture = true; t.mipmapEnabled = false; t.npotScale = TextureImporterNPOTScale.None; t.maxTextureSize = 4096;
            t.wrapModeU = TextureWrapMode.Repeat; t.wrapModeV = TextureWrapMode.Clamp; t.filterMode = FilterMode.Bilinear; t.textureCompression = TextureImporterCompression.CompressedHQ; t.alphaSource = TextureImporterAlphaSource.None;
        }
    }
}
