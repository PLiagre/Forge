using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Forge.Montagne.Destruction
{
    // Crée la scène `Forge_Montagne_Destruction.unity` branchée aux réglages de la ville de montagne
    // et l'inscrit dans la liste du build sans changer la première scène du jeu :
    //   Unity -batchmode -quit -projectPath 3d/unity -executeMethod Forge.Montagne.Destruction.FabriqueDestruction.CreerScene
    //   Unity -batchmode -quit -projectPath 3d/unity -executeMethod Forge.Montagne.Destruction.FabriqueDestruction.ConstruireDemo -forgeSortie <dossier>
    public static class FabriqueDestruction
    {
        public const string SCENE = FabriqueDeMontagne.RACINE + "Scenes/" + TerrainDeSiege.SCENE + ".unity";
        const string SHADER_EFFET = FabriqueDeMontagne.RACINE + "Destruction/EffetDestruction.shader";

        [MenuItem("Forge/Montagne/Créer la scène de destruction")]
        public static void CreerScene()
        {
            Directory.CreateDirectory(FabriqueDeMontagne.RACINE + "Scenes");
            AssetDatabase.Refresh();

            var reglages = AssetDatabase.LoadAssetAtPath<ReglagesDeMontagne>(FabriqueDeMontagne.REGLAGES)
                ?? throw new FileNotFoundException("réglages absents : " + FabriqueDeMontagne.REGLAGES);
            var shader = AssetDatabase.LoadAssetAtPath<Shader>(SHADER_EFFET)
                ?? throw new FileNotFoundException("shader absent : " + SHADER_EFFET);

            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var camera = new GameObject("Caméra") { tag = "MainCamera" }.AddComponent<Camera>();
            camera.gameObject.AddComponent<AudioListener>();
            camera.fieldOfView = 52f;

            var racine = new GameObject("Terrain de siège — Destruction");
            var ville = racine.AddComponent<VilleDeMontagne>();
            ville.reglages = reglages;
            ville.vue = camera;
            ville.anneauxDuSol = 8;

            var terrain = racine.AddComponent<TerrainDeSiege>();
            terrain.shaderEffet = shader;

            EditorSceneManager.SaveScene(scene, SCENE);

            if (EditorBuildSettings.scenes.All(s => s.path != SCENE))
            {
                EditorBuildSettings.scenes = EditorBuildSettings.scenes
                    .Append(new EditorBuildSettingsScene(SCENE, true))
                    .ToArray();
            }

            AssetDatabase.SaveAssets();
            Debug.Log("DESTRUCTION : scène créée et inscrite au build : " + SCENE);
        }

        // Construit un exécutable Windows autonome ouvrant directement la démo de destruction.
        public static void ConstruireDemo()
        {
            if (!File.Exists(SCENE)) CreerScene();
            var args = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(args, "-forgeSortie");
            string sortie = i >= 0 && i + 1 < args.Length
                ? args[i + 1]
                : Path.GetFullPath(Path.Combine(Application.dataPath, "../../../builds/destruction-decor"));
            Directory.CreateDirectory(sortie);

            var rapport = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = new[] { SCENE },
                locationPathName = Path.Combine(sortie, "Forge_Destruction.exe"),
                target = BuildTarget.StandaloneWindows64,
                options = BuildOptions.None,
            });
            var s = rapport.summary;
            Debug.Log($"BUILD_DEMO_DESTRUCTION : {s.result}, {s.totalErrors} erreur(s), {s.totalSize / (1024 * 1024)} Mo, {s.totalTime}");
            EditorApplication.Exit(s.result == BuildResult.Succeeded ? 0 : 1);
        }
    }
}
