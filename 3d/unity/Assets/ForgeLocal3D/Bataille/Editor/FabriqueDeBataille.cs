using System.IO;
using System.Linq;
using Forge.Montagne;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Forge.Bataille
{
    // Range les corps, les shaders et la scène de la bataille dans les assets que le jeu lit :
    //   Unity -batchmode -quit -projectPath 3d/unity -executeMethod Forge.Bataille.FabriqueDeBataille.Tout
    // À relancer quand un soldat s'ajoute ou change de nom. Rejouée sans changement, elle ne modifie rien.
    public static class FabriqueDeBataille
    {
        public const string RACINE = "Assets/ForgeLocal3D/Bataille/", REGLAGES = RACINE + "Reglages/Bataille.asset", SCENE = RACINE + "Scenes/" + ChampDeBataille.SCENE + ".unity";

        [MenuItem("Forge/Bataille/Tout refaire")]
        public static void Tout()
        {
            Directory.CreateDirectory(RACINE + "Reglages"); Directory.CreateDirectory(RACINE + "Scenes"); AssetDatabase.Refresh(); FaireLesReglages(); FaireLaScene();
            Inscrire(); AssetDatabase.SaveAssets(); Debug.Log("BATAILLE : réglages et scène faits");
        }

        // La scène au nombre de celles du build : sans quoi la carte ne peut pas l'ouvrir.
        public static void Inscrire() { if (EditorBuildSettings.scenes.All(s => s.path != SCENE)) EditorBuildSettings.scenes = EditorBuildSettings.scenes.Append(new EditorBuildSettingsScene(SCENE, true)).ToArray(); }

        static T Lire<T>(string chemin) where T : Object => AssetDatabase.LoadAssetAtPath<T>(chemin) ?? throw new FileNotFoundException("asset absent : " + chemin);

        public static void FaireLesReglages()
        {
            var r = AssetDatabase.LoadAssetAtPath<ReglagesDeBataille>(REGLAGES); if (r == null) { r = ScriptableObject.CreateInstance<ReglagesDeBataille>(); AssetDatabase.CreateAsset(r, REGLAGES); }
            r.montagne = Lire<ReglagesDeMontagne>(FabriqueDeMontagne.REGLAGES); Shader S(string nom) => Lire<Shader>(RACINE + "Shaders/" + nom + ".shader"); r.shaderSoldats = S("Soldats"); r.shaderEnseignes = S("Enseignes"); r.shaderTraits = S("Traits"); r.shaderPoussiere = S("Poussiere"); r.shaderPietinement = S("Pietinement"); r.shaderFracas = Lire<Shader>("Assets/ForgeLocal3D/Montagne/Destruction/EffetDestruction.shader"); r.shaderMarques = S("Marques");
            r.corps = Soldats.CORPS.Select(id => Lire<CorpsDeMontagne>(RACINE + "Corps/" + id + ".corps")).ToArray(); EditorUtility.SetDirty(r);
        }

        // Une caméra, la ville de montagne dont elle emprunte la terre et la lumière, et le champ qui se dresse quand on lui donne une bataille.
        static void FaireLaScene()
        {
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single); var camera = new GameObject("Caméra") { tag = "MainCamera" }.AddComponent<Camera>(); camera.gameObject.AddComponent<AudioListener>(); camera.fieldOfView = 45;
            var champ = new GameObject("Bataille"); var ville = champ.AddComponent<VilleDeMontagne>(); ville.reglages = Lire<ReglagesDeMontagne>(FabriqueDeMontagne.REGLAGES); ville.vue = camera;
            champ.AddComponent<ChampDeBataille>().reglages = Lire<ReglagesDeBataille>(REGLAGES); EditorSceneManager.SaveScene(scene, SCENE);
        }
    }
}
