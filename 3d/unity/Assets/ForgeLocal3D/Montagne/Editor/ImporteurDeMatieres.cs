using System;
using System.IO;
using UnityEditor;
using UnityEditor.AssetImporters;
using UnityEngine;

namespace Forge.Montagne
{
    // Un fichier `.matieres` (écrit par 3d/local3d/montagne/matieres.py) devient deux tableaux de textures BC7. Les images
    // vivent dans `Matieres~/`, que Unity n'importe pas : trois par couche, `<id>_c`, `_n`, `_s`. Le fichier porte leurs
    // empreintes, donc une image changée le change, et l'import repart. Le résultat ne va jamais dans git : il est dans la
    // Library. Une image absente fait échouer l'import en la nommant.
    [ScriptedImporter(2, "matieres")]
    public sealed class ImporteurDeMatieres : ScriptedImporter
    {
        [Serializable] sealed class CoucheLue { public string id = "", empreinte = ""; public float metres, neige, brouiller; public bool neutre; public float[] moyenne; }
        [Serializable] sealed class Fiche { public int taille; public CoucheLue[] couches; }

        public override void OnImportAsset(AssetImportContext ctx)
        {
            var fiche = JsonUtility.FromJson<Fiche>(File.ReadAllText(ctx.assetPath));
            if (fiche?.couches == null || fiche.couches.Length == 0 || fiche.couches.Length > MatieresDeMontagne.COUCHES_MAX)
            { ctx.LogImportError("matières illisibles, vides, ou plus de " + MatieresDeMontagne.COUCHES_MAX + " : " + ctx.assetPath); return; }
            string dossier = Path.Combine(Path.GetDirectoryName(Path.GetDirectoryName(ctx.assetPath)) ?? "", "Matieres~");
            int n = fiche.taille, k = fiche.couches.Length;
            var couleur = new Texture2DArray(n, n, k, TextureFormat.BC7, true, false) { name = "Couleur" };
            var relief = new Texture2DArray(n, n, k, TextureFormat.BC7, true, true) { name = "Relief" };
            var asset = ScriptableObject.CreateInstance<MatieresDeMontagne>();
            asset.couches = new MatieresDeMontagne.Couche[k];
            for (int i = 0; i < k; i++)
            {
                var c = fiche.couches[i];
                Color32[] teinte = Lire(ctx, dossier, c.id + "_c.jpg", n), normale = Lire(ctx, dossier, c.id + "_n.jpg", n), surface = Lire(ctx, dossier, c.id + "_s.jpg", n);
                if (teinte == null || normale == null || surface == null) return;
                for (int p = 0; p < teinte.Length; p++)
                {
                    teinte[p].a = surface[p].b;
                    normale[p] = new Color32(normale[p].r, normale[p].g, surface[p].r, surface[p].g);
                }
                Ranger(teinte, n, couleur, i, false);
                Ranger(normale, n, relief, i, true);
                asset.couches[i] = new MatieresDeMontagne.Couche { id = c.id, metres = c.metres, neutre = c.neutre, neige = c.neige, brouiller = c.brouiller,
                    moyenne = new Color(c.moyenne[0], c.moyenne[1], c.moyenne[2]) };
            }
            foreach (var t in new[] { couleur, relief })
            {
                t.wrapMode = TextureWrapMode.Repeat; t.filterMode = FilterMode.Trilinear; t.anisoLevel = 8;
                t.Apply(false, true);
                ctx.AddObjectToAsset(t.name, t);
            }
            asset.couleur = couleur; asset.relief = relief;
            ctx.AddObjectToAsset("matieres", asset);
            ctx.SetMainObject(asset);
        }

        static Color32[] Lire(AssetImportContext ctx, string dossier, string nom, int taille)
        {
            string chemin = Path.Combine(dossier, nom);
            if (!File.Exists(chemin)) { ctx.LogImportError("image absente : " + chemin); return null; }
            byte[] octets = File.ReadAllBytes(chemin);
            var image = new Texture2D(2, 2, TextureFormat.RGBA32, false, true);
            try
            {
                if (octets.Length < 200 || !image.LoadImage(octets)) { ctx.LogImportError("image illisible (un pointeur LFS ?) : " + chemin); return null; }
                if (image.width != taille || image.height != taille) { ctx.LogImportError(nom + " : " + image.width + " × " + image.height + " au lieu de " + taille); return null; }
                return image.GetPixels32();
            }
            finally { DestroyImmediate(image); }
        }

        // La chaîne de réductions est celle de Unity ; chaque niveau se comprime puis se range dans sa couche.
        static void Ranger(Color32[] pixels, int n, Texture2DArray cible, int couche, bool lineaire)
        {
            var t = new Texture2D(n, n, TextureFormat.RGBA32, true, lineaire);
            t.SetPixels32(pixels);
            t.Apply(true, false);
            EditorUtility.CompressTexture(t, TextureFormat.BC7, UnityEditor.TextureCompressionQuality.Normal);
            for (int m = 0; m < t.mipmapCount; m++) cible.SetPixelData(t.GetPixelData<byte>(m), m, couche);
            DestroyImmediate(t);
        }
    }
}
