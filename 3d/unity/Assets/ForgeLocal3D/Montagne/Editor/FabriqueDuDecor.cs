using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Pont;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Range dans `Forge.Pont` ce que la carte reprend de Chambéry : ses matières de sol, et le cliché de chacun de ses arbres.
    //   Unity -batchmode -quit -projectPath 3d/unity -executeMethod Forge.Montagne.FabriqueDuDecor.Tout
    // À relancer quand `Sol.matieres` ou `Arbres.asset` changent.
    public static class FabriqueDuDecor
    {
        const string DOSSIER = "Assets/ForgeLocal3D/Pont/Resources/Forge/", DECOR = DOSSIER + "DecorDeCarte.asset", ARBRES = DOSSIER + "arbres-de-carte.png", NORMALES = DOSSIER + "arbres-de-carte-normales.png";
        // Vus de haut seulement : la carte se regarde de biais au plus près, et à la verticale de loin.
        static readonly float[] ELEVATIONS = { 38, 56, 90 };
        const int CASE = 128, GRAND = 4; // le côté d'un cliché, et de combien il se prend plus grand avant d'être réduit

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
            Photographier(decor);
            EditorUtility.SetDirty(decor); AssetDatabase.SaveAssets();
            Debug.Log("DÉCOR DE LA CARTE : " + decor.couches.Length + " matières, " + decor.silhouettes.Length + " silhouettes");
        }

        // Les clichés se prennent par la passe « Cliche » de l'arbre de Chambéry : sa couleur nue, puis sa normale et la lumière de sa couronne.
        static void Photographier(DecorDeCarte decor)
        {
            var modeles = AssetDatabase.LoadAssetAtPath<ArbresDeMontagne>(FabriqueDeMontagne.ARBRES) ?? throw new FileNotFoundException("arbres de Chambéry");
            var shader = AssetDatabase.LoadAssetAtPath<Shader>(FabriqueDeMontagne.RACINE + "Shaders/Arbre.shader"); var arbre = new Material(shader); arbre.SetTexture("_Planche", modeles.planche); arbre.SetTexture("_Relief", modeles.relief);
            int passe = arbre.FindPass("Cliche"); var silhouettes = new List<DecorDeCarte.Silhouette>(); var maillages = new List<Mesh>();
            foreach (var e in modeles.essences.Where(e => e.Espece != "buisson"))
                foreach (bool nue in e.Espece == "sapin" ? new[] { false } : new[] { false, true })
                {
                    float bas = Mathf.Max(e.bas.y, 0), demi = Mathf.Max((e.haut.y - bas) / 2, Mathf.Max(e.haut.x, -e.bas.x), Mathf.Max(e.haut.z, -e.bas.z)) * 1.04f;
                    silhouettes.Add(new DecorDeCarte.Silhouette { essence = e.nom, rangee = silhouettes.Count, nue = nue, milieu = (e.haut.y + bas) / 2, demi = demi }); maillages.Add(e.proche);
                }
            int colonnes = ELEVATIONS.Length, rangees = silhouettes.Count, cote = CASE * GRAND;
            var grande = new RenderTexture(cote, cote, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB); var grandeNormale = new RenderTexture(cote, cote, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
            var couleurs = new Color[colonnes * CASE * rangees * CASE]; var normales = new Color[couleurs.Length];
            for (int s = 0; s < rangees; s++)
                for (int c = 0; c < colonnes; c++)
                {
                    float el = ELEVATIONS[c] * Mathf.Deg2Rad; var vers = new Vector3(0, Mathf.Sin(el), -Mathf.Cos(el)); Vector3 droite = Vector3.right, haut = Vector3.Cross(vers, droite).normalized, milieu = new Vector3(0, silhouettes[s].milieu, 0);
                    if (haut.z < 0 && haut.y <= 0) haut = -haut;
                    float r = silhouettes[s].demi; var m = Matrix4x4.zero;
                    void Ligne(int l, Vector3 axe) { for (int k = 0; k < 3; k++) m[l, k] = axe[k] / r; m[l, 3] = -Vector3.Dot(axe, milieu) / r; }
                    Ligne(0, droite); Ligne(1, haut); for (int k = 0; k < 3; k++) m[2, k] = -vers[k] / (4 * r); m[2, 3] = 0.5f + Vector3.Dot(vers, milieu) / (4 * r); m[3, 3] = 1;
                    var bloc = new MaterialPropertyBlock(); bloc.SetMatrix("_VueDuCliche", CarteDuCiel.Orienter(m)); bloc.SetFloat("_FeuillesDuCliche", silhouettes[s].nue ? 0 : 1);
                    using (var cmd = new CommandBuffer())
                    {
                        cmd.SetRenderTarget(new RenderTargetIdentifier[] { grande, grandeNormale }, grande.depthBuffer); cmd.ClearRenderTarget(true, true, Color.clear, 1);
                        cmd.DrawMesh(maillages[s], Matrix4x4.identity, arbre, 0, passe, bloc); Graphics.ExecuteCommandBuffer(cmd);
                    }
                    Color[] grands = Lire(grande, true), grandes = Lire(grandeNormale, false);
                    for (int y = 0; y < CASE; y++)
                        for (int x = 0; x < CASE; x++)
                        {
                            Color somme = Color.clear, sommeN = Color.clear; float part = 0;
                            for (int b = 0; b < GRAND; b++) for (int a = 0; a < GRAND; a++) { int k = (y * GRAND + b) * cote + x * GRAND + a; float w = grands[k].a; part += w; somme += grands[k] * w; sommeN += grandes[k] * w; }
                            int ou = (s * CASE + y) * colonnes * CASE + c * CASE + x; if (part > 0) { somme /= part; sommeN /= part; }
                            somme.a = part / (GRAND * GRAND); couleurs[ou] = somme; normales[ou] = sommeN;
                        }
                    Deborder(couleurs, normales, c * CASE, s * CASE, colonnes * CASE);
                }
            Ecrire(ARBRES, couleurs, colonnes * CASE, rangees * CASE); Ecrire(NORMALES, normales, colonnes * CASE, rangees * CASE);
            grande.Release(); grandeNormale.Release(); UnityEngine.Object.DestroyImmediate(arbre);
            AssetDatabase.Refresh();
            foreach (var (chemin, couleur) in new[] { (ARBRES, true), (NORMALES, false) })
            {
                var t = (TextureImporter)AssetImporter.GetAtPath(chemin); t.textureShape = TextureImporterShape.Texture2D; t.sRGBTexture = couleur; t.mipmapEnabled = true; t.mipMapsPreserveCoverage = false; t.maxTextureSize = 4096; t.npotScale = TextureImporterNPOTScale.None; t.wrapMode = TextureWrapMode.Clamp; t.filterMode = FilterMode.Trilinear;
                t.textureCompression = TextureImporterCompression.CompressedHQ; t.alphaSource = TextureImporterAlphaSource.FromInput; t.alphaIsTransparency = false; t.SaveAndReimport();
            }
            decor.arbres = AssetDatabase.LoadAssetAtPath<Texture2D>(ARBRES); decor.normales = AssetDatabase.LoadAssetAtPath<Texture2D>(NORMALES); decor.silhouettes = silhouettes.ToArray(); decor.elevations = ELEVATIONS;
        }
        // La couleur du feuillage déborde de sa découpe, pour que ses réductions ne la mêlent pas de noir.
        static void Deborder(Color[] couleurs, Color[] normales, int x0, int y0, int largeur)
        {
            var pleins = new bool[CASE * CASE]; for (int y = 0; y < CASE; y++) for (int x = 0; x < CASE; x++) pleins[y * CASE + x] = couleurs[(y0 + y) * largeur + x0 + x].a > 0;
            for (int tour = 0; tour < 24; tour++)
            {
                var suite = (bool[])pleins.Clone();
                for (int y = 0; y < CASE; y++)
                    for (int x = 0; x < CASE; x++)
                    {
                        if (pleins[y * CASE + x]) continue; Color c = Color.clear, n = Color.clear; int nb = 0;
                        for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) { int u = x + a, v = y + b; if (u < 0 || v < 0 || u >= CASE || v >= CASE || !pleins[v * CASE + u]) continue; int k = (y0 + v) * largeur + x0 + u; c += couleurs[k]; n += normales[k]; nb++; }
                        if (nb == 0) continue; int ou = (y0 + y) * largeur + x0 + x; c /= nb; c.a = 0; couleurs[ou] = c; normales[ou] = n / nb; suite[y * CASE + x] = true;
                    }
                pleins = suite;
            }
        }
        static Color[] Lire(RenderTexture rt, bool couleur)
        {
            RenderTexture.active = rt; var t = new Texture2D(rt.width, rt.height, TextureFormat.RGBA32, false, !couleur); t.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0); t.Apply(); RenderTexture.active = null;
            var c = t.GetPixels(); UnityEngine.Object.DestroyImmediate(t); return c;
        }
        static void Ecrire(string chemin, Color[] pixels, int largeur, int hauteur)
        {
            var t = new Texture2D(largeur, hauteur, TextureFormat.RGBA32, false, true); t.SetPixels(pixels); t.Apply(); File.WriteAllBytes(chemin, t.EncodeToPNG()); UnityEngine.Object.DestroyImmediate(t);
        }
    }
}
