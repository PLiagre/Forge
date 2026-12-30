using System;
using System.IO;
using System.Text;
using Unity.Collections;
using UnityEditor;
using UnityEditor.AssetImporters;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Un fichier `.corps` (écrit par 3d/local3d/gens/corps.py) devient un `CorpsDeMontagne` : ses maillages, ses gestes, ses prises, et ses
    // trois images compressées. Les images vivent dans `Corps~/`, que Unity n'importe pas ; le fichier porte leurs empreintes, donc une image
    // changée le change, et l'import repart. Une image absente fait échouer l'import en la nommant.
    [ScriptedImporter(4, "corps")]
    public sealed class ImporteurDeCorps : ScriptedImporter
    {
        [Serializable] sealed class NiveauLu { public int sommets, indices, position, normale, tangente, uv, rangs, poids, triangles; }
        [Serializable] sealed class GesteLu { public string nom = ""; public int debut, images; public float cadence, vitesse_m_s, instant; public float[] main_m; }
        [Serializable] sealed class PriseLue { public string nom = "", piece = ""; public int os; public float[] matrice; }
        [Serializable] sealed class Entete { public string id = ""; public float taille_m; public int os, images_de_gestes, animation; public NiveauLu[] niveaux; public GesteLu[] gestes; public PriseLue[] prises; }

        const string SIGNE = "CORPS001";

        public override void OnImportAsset(AssetImportContext ctx)
        {
            byte[] octets = File.ReadAllBytes(ctx.assetPath);
            if (octets.Length < 16 || Encoding.ASCII.GetString(octets, 0, 8) != SIGNE) { ctx.LogImportError("corps illisible (un pointeur LFS ?) : " + ctx.assetPath); return; }
            int long_ = BitConverter.ToInt32(octets, 8), debut = 12 + long_;
            var e = JsonUtility.FromJson<Entete>(Encoding.UTF8.GetString(octets, 12, long_));
            if (e?.niveaux == null || e.niveaux.Length < CorpsDeMontagne.NIVEAUX || e.niveaux.Length > CorpsDeMontagne.NIVEAUX_AU_PLUS || e.gestes == null || e.gestes.Length == 0 || e.os <= 0 || e.prises == null || Array.Exists(e.prises, q => q.matrice == null || q.matrice.Length != 12) || Array.Exists(e.gestes, x => x.main_m == null || x.main_m.Length != 3)) { ctx.LogImportError("corps incomplet : " + ctx.assetPath); return; }
            var c = ScriptableObject.CreateInstance<CorpsDeMontagne>(); c.id = e.id; c.taille = e.taille_m; c.niveaux = new Mesh[e.niveaux.Length];
            for (int k = 0; k < e.niveaux.Length; k++) { c.niveaux[k] = Maillage(octets, debut, e.niveaux[k], e.id + " " + k, e.taille_m); ctx.AddObjectToAsset("niveau " + k, c.niveaux[k]); }

            var g = new Texture2D(e.os * 3, e.images_de_gestes, TextureFormat.RGBAFloat, false, true) { name = "Gestes", filterMode = FilterMode.Point, wrapMode = TextureWrapMode.Clamp };
            int taille = e.os * 3 * e.images_de_gestes * 16; var brut = new byte[taille]; Buffer.BlockCopy(octets, debut + e.animation, brut, 0, taille); g.LoadRawTextureData(brut); g.Apply(false, true);
            c.gestes = g; ctx.AddObjectToAsset("gestes", g);
            c.liste = Array.ConvertAll(e.gestes, x => new CorpsDeMontagne.Geste { nom = x.nom, debut = x.debut, images = x.images, cadence = x.cadence, vitesse = x.vitesse_m_s, instant = x.instant, main = new Vector3(x.main_m[0], x.main_m[1], x.main_m[2]) });
            c.prises = Array.ConvertAll(e.prises, q => { Vector4 L(int k) => new Vector4(q.matrice[k], q.matrice[k + 1], q.matrice[k + 2], q.matrice[k + 3]); return new CorpsDeMontagne.Prise { nom = q.nom, piece = q.piece, os = q.os, a = L(0), b = L(4), c = L(8) }; });

            string dossier = Path.Combine(Path.GetDirectoryName(Path.GetDirectoryName(ctx.assetPath)) ?? "", "Corps~", e.id + "_");
            Color32[] teinte = Lire(ctx, dossier + "c.jpg", out int n), normale = Lire(ctx, dossier + "n.jpg", out int n2), surface = Lire(ctx, dossier + "s.jpg", out int n3), etoffes = Lire(ctx, dossier + "r.png", out int m);
            if (teinte == null || normale == null || surface == null || etoffes == null) return;
            if (n != n2 || n != n3) { ctx.LogImportError(e.id + " : ses images n'ont pas la même taille"); return; }
            for (int p = 0; p < normale.Length; p++) normale[p] = new Color32(normale[p].r, normale[p].g, surface[p].r, surface[p].g);
            c.couleur = Comprimer(teinte, n, false, "Couleur"); c.relief = Comprimer(normale, n, true, "Relief"); c.etoffes = Comprimer(etoffes, m, true, "Étoffes");
            foreach (var t in new[] { c.couleur, c.relief, c.etoffes }) ctx.AddObjectToAsset(t.name, t);
            ctx.AddObjectToAsset("corps", c); ctx.SetMainObject(c);
        }

        // Un sommet : place, normale, tangente, place dans l'atlas, puis quatre os et leurs poids sur huit bits.
        static Mesh Maillage(byte[] octets, int debut, NiveauLu n, string nom, float taille)
        {
            float F(int ou) => BitConverter.ToSingle(octets, debut + ou);
            int v = n.sommets; var place = new Vector3[v]; var normale = new Vector3[v]; var tangente = new Vector4[v]; var uv = new Vector2[v]; var rangs = new NativeArray<Color32>(v, Allocator.Temp); var poids = new NativeArray<Color32>(v, Allocator.Temp);
            for (int i = 0; i < v; i++)
            {
                place[i] = new Vector3(F(n.position + i * 12), F(n.position + i * 12 + 4), F(n.position + i * 12 + 8)); normale[i] = new Vector3(F(n.normale + i * 16), F(n.normale + i * 16 + 4), F(n.normale + i * 16 + 8));
                tangente[i] = new Vector4(F(n.tangente + i * 16), F(n.tangente + i * 16 + 4), F(n.tangente + i * 16 + 8), F(n.tangente + i * 16 + 12)); uv[i] = new Vector2(F(n.uv + i * 8), F(n.uv + i * 8 + 4));
                int r = debut + n.rangs + i * 4, w = debut + n.poids + i * 4; rangs[i] = new Color32(octets[r], octets[r + 1], octets[r + 2], octets[r + 3]); poids[i] = new Color32(octets[w], octets[w + 1], octets[w + 2], octets[w + 3]);
            }
            var t = new int[n.indices]; Buffer.BlockCopy(octets, debut + n.triangles, t, 0, n.indices * 4);
            var m = new Mesh { name = nom };
            m.SetVertexBufferParams(v,
                new VertexAttributeDescriptor(VertexAttribute.Position, VertexAttributeFormat.Float32, 3, 0), new VertexAttributeDescriptor(VertexAttribute.Normal, VertexAttributeFormat.Float32, 3, 0), new VertexAttributeDescriptor(VertexAttribute.Tangent, VertexAttributeFormat.Float32, 4, 0),
                new VertexAttributeDescriptor(VertexAttribute.TexCoord0, VertexAttributeFormat.Float32, 2, 0), new VertexAttributeDescriptor(VertexAttribute.TexCoord1, VertexAttributeFormat.UNorm8, 4, 1), new VertexAttributeDescriptor(VertexAttribute.TexCoord2, VertexAttributeFormat.UNorm8, 4, 1));
            var fil = new float[v * 12]; for (int i = 0; i < v; i++) { int o = i * 12; fil[o] = place[i].x; fil[o + 1] = place[i].y; fil[o + 2] = place[i].z; fil[o + 3] = normale[i].x; fil[o + 4] = normale[i].y; fil[o + 5] = normale[i].z; fil[o + 6] = tangente[i].x; fil[o + 7] = tangente[i].y; fil[o + 8] = tangente[i].z; fil[o + 9] = tangente[i].w; fil[o + 10] = uv[i].x; fil[o + 11] = uv[i].y; }
            m.SetVertexBufferData(fil, 0, 0, fil.Length, 0);
            var os = new Color32[v * 2]; for (int i = 0; i < v; i++) { os[i * 2] = rangs[i]; os[i * 2 + 1] = poids[i]; } m.SetVertexBufferData(os, 0, 0, os.Length, 1); rangs.Dispose(); poids.Dispose();
            m.indexFormat = v > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16; m.SetTriangles(t, 0, false);
            // Tous ses gestes tiennent là-dedans : un bras levé, un corps assis, un pas.
            m.bounds = new Bounds(new Vector3(0, taille * 0.55f, 0), new Vector3(taille * 1.3f, taille * 1.35f, taille * 1.3f)); m.UploadMeshData(true); return m;
        }

        static Color32[] Lire(AssetImportContext ctx, string chemin, out int taille)
        {
            taille = 0; if (!File.Exists(chemin)) { ctx.LogImportError("image absente : " + chemin); return null; }
            byte[] octets = File.ReadAllBytes(chemin); var image = new Texture2D(2, 2, TextureFormat.RGBA32, false, true);
            try
            {
                if (octets.Length < 200 || !image.LoadImage(octets)) { ctx.LogImportError("image illisible (un pointeur LFS ?) : " + chemin); return null; }
                if (image.width != image.height || !Mathf.IsPowerOfTwo(image.width)) { ctx.LogImportError(chemin + " : " + image.width + " × " + image.height + ", un carré attendu"); return null; }
                taille = image.width; return image.GetPixels32();
            }
            finally { DestroyImmediate(image); }
        }

        static Texture2D Comprimer(Color32[] pixels, int n, bool lineaire, string nom)
        {
            var t = new Texture2D(n, n, TextureFormat.RGBA32, true, lineaire) { name = nom, wrapMode = TextureWrapMode.Repeat, filterMode = FilterMode.Trilinear, anisoLevel = 4 };
            t.SetPixels32(pixels); t.Apply(true, false); EditorUtility.CompressTexture(t, TextureFormat.BC7, UnityEditor.TextureCompressionQuality.Normal); t.Apply(false, true); return t;
        }
    }
}
