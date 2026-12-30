using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Montagne;
using Forge.Pont;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;

namespace Forge.Bataille.Tests
{
    // Ce que la bataille emporte dans le jeu : ses shaders compilent, ses corps savent leurs gestes, ses réglages les nomment tous et sa scène entre dans le build.
    public sealed class AssetsDeBatailleTests
    {
        const string RACINE = FabriqueDeBataille.RACINE;
        static T Lire<T>(string nom) where T : Object { var a = AssetDatabase.LoadAssetAtPath<T>(RACINE + nom); Assert.IsNotNull(a, nom); return a; }
        static IEnumerable<string> Shaders() => Directory.GetFiles(RACINE + "Shaders", "*.shader").Select(Path.GetFileName);

        [Test] public void Les_shaders_sont_tous_la() => Assert.GreaterOrEqual(Shaders().Count(), 6);

        [TestCaseSource(nameof(Shaders))] public void Un_shader_compile_dans_toutes_ses_passes(string nom)
        {
            var shader = Lire<Shader>("Shaders/" + nom); var materiau = new Material(shader); string[] siens = shader.keywordSpace.keywords.Where(k => !k.isOverridable).Select(k => k.name).ToArray();
            try
            {
                Assert.Greater(materiau.passCount, 0); foreach (string mot in siens.Prepend(null)) { materiau.shaderKeywords = mot == null ? new string[0] : new[] { mot }; for (int passe = 0; passe < materiau.passCount; passe++) ShaderUtil.CompilePass(materiau, passe, true); }
                var erreurs = ShaderUtil.GetShaderMessages(shader).Where(m => m.severity == UnityEditor.Rendering.ShaderCompilerMessageSeverity.Error).Select(m => m.message + " (ligne " + m.line + ")").ToArray(); Assert.IsTrue(erreurs.Length == 0 && !ShaderUtil.ShaderHasError(shader), nom + " : " + string.Join(" ; ", erreurs));
            }
            finally { Object.DestroyImmediate(materiau); }
        }

        [Test] public void Les_reglages_nomment_tout_et_dans_l_ordre()
        {
            var r = Lire<ReglagesDeBataille>("Reglages/Bataille.asset"); Assert.IsNotNull(r.montagne); foreach (var champ in typeof(ReglagesDeBataille).GetFields().Where(c => c.FieldType == typeof(Shader))) Assert.IsNotNull(champ.GetValue(r) as Shader, champ.Name); CollectionAssert.AreEqual(Soldats.CORPS, r.corps.Select(c => c.id), "chaque corps à son rang, aucun remplaçant");
        }

        static IEnumerable<string> Corps() => Soldats.CORPS;
        [TestCaseSource(nameof(Corps))] public void Un_soldat_a_ses_niveaux_ses_etoffes_et_ses_gestes(string id)
        {
            var c = Lire<CorpsDeMontagne>("Corps/" + id + ".corps"); Assert.AreEqual(Soldats.NIVEAUX, c.niveaux.Length); var sommets = c.niveaux.Select(m => m.vertexCount).ToArray(); for (int k = 1; k < sommets.Length; k++) Assert.Less(sommets[k], sommets[k - 1] * 0.7f, "le niveau " + k + " n'allège rien"); bool monte = System.Array.IndexOf(Soldats.CORPS, id) >= Soldats.PREMIER_A_CHEVAL; Assert.Less(c.niveaux[^1].triangles.Length / 3, monte ? 560 : 420, "le plus lointain, en triangles : un homme et son cheval en comptent deux");
            foreach (var t in new[] { c.couleur, c.relief, c.etoffes, c.gestes }) Assert.IsNotNull(t); Assert.That(c.taille, monte ? Is.InRange(2.2f, 2.9f) : Is.InRange(1.5f, 2.1f), "sa taille, en mètres");
            var table = Soldats.Table(new[] { c }); foreach (var g in new[] { Mouvement.Marche, Mouvement.Course, Mouvement.Charge, Mouvement.Fuite }) Assert.Greater(table[(int)g].vitesse, 0.5f, g + " : ses pieds glisseraient"); foreach (var g in new[] { Mouvement.Frappe, Mouvement.Frappe2 }) Assert.That(table[(int)g].instant, Is.InRange(0.1f, 0.95f), g + " : le moment où le coup porte");
            foreach (var g in new[] { Mouvement.Mort1, Mouvement.Mort2 }) Assert.That(table[(int)g].duree, Is.InRange(0.5f, 4), g + ", en secondes"); if (id == Soldats.ARBALETRIER || id == Soldats.ARCHER) { Assert.IsTrue(c.liste.Any(x => x.nom == "tire") && c.liste.Any(x => x.nom == "recharge")); Assert.Greater(table[(int)Mouvement.Tire].main.y, 0.8f, "le trait part de ses mains"); }
        }

        [Test] public void La_scene_entre_dans_le_build()
        {
            Assert.AreEqual(1, EditorBuildSettings.scenes.Count(s => s.path == FabriqueDeBataille.SCENE && s.enabled)); Assert.IsTrue(File.Exists(FabriqueDeBataille.SCENE)); Assert.AreEqual(PassageALaBataille.SCENE, Path.GetFileNameWithoutExtension(FabriqueDeBataille.SCENE));
        }
    }
}
