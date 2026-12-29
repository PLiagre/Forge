using System;
using System.IO;
using System.Linq;
using Forge.Pont;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne
{
    // Range dans `Forge.Pont` ce que la carte reprend de Chambéry : ses matières de sol, et la planche de sa flore.
    //   Unity -batchmode -quit -projectPath 3d/unity -executeMethod Forge.Montagne.FabriqueDuDecor.Tout
    // À relancer quand `Sol.matieres` change, ou quand `3d/local3d/carte/silhouettes.py` a refait la planche.
    public static class FabriqueDuDecor
    {
        const string DOSSIER = "Assets/ForgeLocal3D/Pont/Resources/Forge/", DECOR = DOSSIER + "DecorDeCarte.asset", ARBRES = DOSSIER + "arbres-de-carte.png", LUMIERES = DOSSIER + "arbres-de-carte-lumiere.png";
        const string FICHE = FabriqueDeMontagne.RACINE + "Modeles/arbres-de-carte.json";
        [Serializable] class Fiche { public int cote, colonnes, rangees; public float[] elevations; public float soleil, ciel; public Forme[] silhouettes; }
        [Serializable] class Forme { public string essence; public bool nue; public int @case; public float milieu, demi; }

        [MenuItem("Forge/Carte/Refaire le décor")]
        public static void Tout()
        {
            var decor = AssetDatabase.LoadAssetAtPath<DecorDeCarte>(DECOR);
            if (decor == null) { decor = ScriptableObject.CreateInstance<DecorDeCarte>(); AssetDatabase.CreateAsset(decor, DECOR); }
            var sol = AssetDatabase.LoadAssetAtPath<MatieresDeMontagne>(FabriqueDeMontagne.RACINE + "Matieres/Sol.matieres") ?? throw new FileNotFoundException("matières du sol de Chambéry");
            decor.matieres = sol.couleur; decor.reliefs = sol.relief;
            decor.couches = DecorDeCarte.MATIERES.Select(id =>
            {
                int k = sol.Indice(id); Color c = sol.couches[k].moyenne.linear; return new Vector4(1 / Mathf.Max(c.r, 0.01f), 1 / Mathf.Max(c.g, 0.01f), 1 / Mathf.Max(c.b, 0.01f), k);
            }).ToArray();
            Planter(decor);
            EditorUtility.SetDirty(decor); AssetDatabase.SaveAssets();
            Debug.Log("DÉCOR DE LA CARTE : " + decor.couches.Length + " matières, " + decor.silhouettes.Length + " silhouettes");
        }

        static void Planter(DecorDeCarte decor)
        {
            foreach (var (chemin, couleur) in new[] { (ARBRES, true), (LUMIERES, false) })
            {
                AssetDatabase.ImportAsset(chemin, ImportAssetOptions.ForceUpdate); var t = AssetImporter.GetAtPath(chemin) as TextureImporter ?? throw new FileNotFoundException(chemin);
                t.textureShape = TextureImporterShape.Texture2D; t.sRGBTexture = couleur; t.mipmapEnabled = true; t.mipMapsPreserveCoverage = false; t.maxTextureSize = 4096; t.npotScale = TextureImporterNPOTScale.None; t.wrapMode = TextureWrapMode.Clamp; t.filterMode = FilterMode.Trilinear;
                t.textureCompression = TextureImporterCompression.CompressedHQ; t.alphaSource = TextureImporterAlphaSource.FromInput; t.alphaIsTransparency = false; t.SaveAndReimport();
            }
            Fiche f = JsonUtility.FromJson<Fiche>(File.ReadAllText(FICHE)); decor.arbres = AssetDatabase.LoadAssetAtPath<Texture2D>(ARBRES); decor.lumieres = AssetDatabase.LoadAssetAtPath<Texture2D>(LUMIERES);
            decor.colonnes = f.colonnes; decor.rangees = f.rangees; decor.elevations = f.elevations; decor.soleil = f.soleil; decor.ciel = f.ciel;
            decor.silhouettes = f.silhouettes.Select(s => new DecorDeCarte.Silhouette { essence = s.essence, nue = s.nue, premiere = s.@case, milieu = s.milieu, demi = s.demi }).ToArray();
        }
    }
}
