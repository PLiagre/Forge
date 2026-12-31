using System;
using System.IO;
using System.Linq;
using Forge.Pont;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne
{
    // Range dans `Forge.Pont` ce que la carte reprend de Chambéry, ses matières de sol et la planche de sa flore, et ce que la plume y dessine de loin.
    //   Unity -batchmode -quit -projectPath 3d/unity -executeMethod Forge.Montagne.FabriqueDuDecor.Tout
    // À relancer quand `Sol.matieres` change, ou quand `silhouettes.py` ou `encres.py` (`3d/local3d/carte/`) a refait une planche.
    public static class FabriqueDuDecor
    {
        const string DOSSIER = "Assets/ForgeLocal3D/Pont/Resources/Forge/", DECOR = DOSSIER + "DecorDeCarte.asset", ARBRES = DOSSIER + "arbres-de-carte.png", LUMIERES = DOSSIER + "arbres-de-carte-lumiere.png",
            ENCRES = DOSSIER + "encres-de-carte.png", VILLES = DOSSIER + "villes-de-carte.png", ORNEMENTS = DOSSIER + "ornements-de-carte.png", TERROIRS = DOSSIER + "terroirs-de-carte.png", FICHE_DES_ENCRES = FabriqueDeMontagne.RACINE + "Modeles/encres-de-carte.json";
        const string FICHE = FabriqueDeMontagne.RACINE + "Modeles/arbres-de-carte.json";
        [Serializable] class Fiche { public int cote, colonnes, rangees; public float[] elevations; public float soleil, ciel; public Forme[] silhouettes; }
        [Serializable] class Forme { public string essence; public bool nue; public int @case; public float milieu, demi; }
        [Serializable] class FicheDesEncres { public Planche encres, villes; }
        [Serializable] class Planche { public int colonnes, rangees, @case, pied, variantes; public DecorDeCarte.Sorte[] dessins; public string[] facons; }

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
            Planter(decor); Dessiner(decor);
            EditorUtility.SetDirty(decor); AssetDatabase.SaveAssets();
            Debug.Log("DÉCOR DE LA CARTE : " + decor.couches.Length + " matières, " + decor.silhouettes.Length + " silhouettes, " + decor.sortes.Sum(s => s.nombre) + " dessins");
        }

        // Une planche, en couleurs ou en données, avec tous ses niveaux.
        static Texture2D Importer(string chemin, bool couleur)
        {
            AssetDatabase.ImportAsset(chemin, ImportAssetOptions.ForceUpdate); var t = AssetImporter.GetAtPath(chemin) as TextureImporter ?? throw new FileNotFoundException(chemin);
            t.textureShape = TextureImporterShape.Texture2D; t.sRGBTexture = couleur; t.mipmapEnabled = true; t.mipMapsPreserveCoverage = false; t.maxTextureSize = 4096; t.npotScale = TextureImporterNPOTScale.None; t.wrapMode = TextureWrapMode.Clamp; t.filterMode = FilterMode.Trilinear;
            t.textureCompression = TextureImporterCompression.CompressedHQ; t.alphaSource = TextureImporterAlphaSource.FromInput; t.alphaIsTransparency = false; t.SaveAndReimport(); return AssetDatabase.LoadAssetAtPath<Texture2D>(chemin);
        }
        static void Dessiner(DecorDeCarte decor)
        {
            FicheDesEncres f = JsonUtility.FromJson<FicheDesEncres>(File.ReadAllText(FICHE_DES_ENCRES)); decor.encres = Importer(ENCRES, false); decor.villes = Importer(VILLES, true); decor.ornements = Importer(ORNEMENTS, true); Importer(TERROIRS, true);
            decor.colonnesDesEncres = f.encres.colonnes; decor.rangeesDesEncres = f.encres.rangees; decor.pied = f.encres.pied / (float)f.encres.@case; decor.sortes = f.encres.dessins;
            decor.colonnesDesVilles = f.villes.colonnes; decor.rangeesDesVilles = f.villes.rangees; decor.variantes = f.villes.variantes; decor.facons = f.villes.facons;
        }

        static void Planter(DecorDeCarte decor)
        {
            Importer(ARBRES, true); Importer(LUMIERES, false);
            Fiche f = JsonUtility.FromJson<Fiche>(File.ReadAllText(FICHE)); decor.arbres = AssetDatabase.LoadAssetAtPath<Texture2D>(ARBRES); decor.lumieres = AssetDatabase.LoadAssetAtPath<Texture2D>(LUMIERES);
            decor.colonnes = f.colonnes; decor.rangees = f.rangees; decor.elevations = f.elevations; decor.soleil = f.soleil; decor.ciel = f.ciel;
            decor.silhouettes = f.silhouettes.Select(s => new DecorDeCarte.Silhouette { essence = s.essence, nue = s.nue, premiere = s.@case, milieu = s.milieu, demi = s.demi }).ToArray();
        }
    }
}
