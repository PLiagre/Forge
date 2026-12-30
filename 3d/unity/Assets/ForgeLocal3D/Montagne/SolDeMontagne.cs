using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Le sol de la ville de montagne. Une hauteur et des masques, en textures ; une grille d'anneaux emboîtés autour de la
    // caméra, dont la maille double d'un anneau au suivant. Le shader lit la hauteur, y ajoute le relief fin (ornières,
    // épaisseur de neige) et fond les sommets d'un anneau dans la maille du suivant : aucune fente entre eux.
    public sealed class SolDeMontagne : MonoBehaviour
    {
        public const int COTE = 160;            // mailles sur le côté d'un anneau
        public const float MAILLE = 0.12f;      // la plus fine, en mètres
        public const float PORTEE_DU_DETAIL = 90f; // au-delà, le relief fin s'efface

        static readonly int CADRE = Shader.PropertyToID("_SolCadre"), GRILLE = Shader.PropertyToID("_SolGrille"), HAUTEUR = Shader.PropertyToID("_SolHauteur"), MASQUES = Shader.PropertyToID("_SolMasques"), CULTURES = Shader.PropertyToID("_SolCultures"), NETS = Shader.PropertyToID("_SolCheminsNets");

        Material materiau; Texture2D textureHauteur, textureMasques, textureCultures;
        readonly List<Transform> anneaux = new List<Transform>();
        Mesh plein, troue;
        float[] hauteurs; ReliefDuSite.Roc[] roches; int n; Vector2 coin; float largeur;

        public Vector2 Coin => coin;
        public float Largeur => largeur;

        public void Preparer(ReglagesDeMontagne reglages, int niveaux)
        {
            materiau = new Material(reglages.shaderSol) { name = "Sol de montagne" };
            reglages.sol.Remplir(materiau, "_SolCouches");
            plein = Grille(false); troue = Grille(true);
            for (int k = 0; k < niveaux; k++)
            {
                var go = new GameObject("Anneau " + k); go.transform.SetParent(transform, false);
                go.transform.localScale = Vector3.one * (MAILLE * (1 << k));
                go.AddComponent<MeshFilter>().sharedMesh = k == 0 ? plein : troue;
                var r = go.AddComponent<MeshRenderer>();
                r.sharedMaterial = materiau; r.shadowCastingMode = ShadowCastingMode.Off; r.lightProbeUsage = LightProbeUsage.Off;
                anneaux.Add(go.transform);
            }
        }

        // La hauteur en mètres, rangée par z croissant puis x croissant, sur `cote` × `cote` points au milieu de leur carreau,
        // et les masques, de même disposition : passage, pavé, distance à l'axe de la rue sur 6 m, terre travaillée. `cultures`,
        // sur le même côté que les masques : chaume, semis, sous-bois, sens des sillons sur un demi-tour ; sans elles, rien ne pousse.
        // `roches`, sur le même côté que la hauteur : là où une falaise la recouvre (`ReliefDuSite.Sol`). `cheminsNets` : la distance à
        // l'axe porte son côté, et le bord d'un chemin se lit d'elle.
        public void Poser(Vector2 coin, float largeur, float[] hauteurs, int cote, half4[] masques, int coteDesMasques, Color32[] cultures = null, ReliefDuSite.Roc[] roches = null, bool cheminsNets = false)
        {
            if (hauteurs.Length != cote * cote) throw new ArgumentException("hauteurs : " + hauteurs.Length + " valeurs pour un côté de " + cote);
            if (masques.Length != coteDesMasques * coteDesMasques) throw new ArgumentException("masques : " + masques.Length + " valeurs pour un côté de " + coteDesMasques);
            if (cultures != null && cultures.Length != masques.Length) throw new ArgumentException("cultures : " + cultures.Length + " valeurs pour " + masques.Length + " masques");
            this.coin = coin; this.largeur = largeur; this.hauteurs = hauteurs; this.roches = roches; n = cote;
            if (textureHauteur != null) Destroy(textureHauteur);
            if (textureMasques != null) Destroy(textureMasques);
            if (textureCultures != null) Destroy(textureCultures);
            textureHauteur = new Texture2D(cote, cote, TextureFormat.RFloat, false, true) { name = "Hauteur du sol", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
            textureHauteur.SetPixelData(hauteurs, 0); textureHauteur.Apply(false, true);
            // Des demi-flottants : en huit bits, la pente de la neige au bord d'un chemin se verrait par paliers.
            textureMasques = new Texture2D(coteDesMasques, coteDesMasques, TextureFormat.RGBAHalf, false, true) { name = "Masques du sol", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
            textureMasques.SetPixelData(masques, 0); textureMasques.Apply(false, true);
            int c = cultures == null ? 1 : coteDesMasques;
            textureCultures = new Texture2D(c, c, TextureFormat.RGBA32, false, true) { name = "Cultures du sol", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
            textureCultures.SetPixelData(cultures ?? new[] { new Color32(0, 0, 0, 102) }, 0); textureCultures.Apply(false, true);
            Shader.SetGlobalTexture(HAUTEUR, textureHauteur); Shader.SetGlobalTexture(MASQUES, textureMasques); Shader.SetGlobalTexture(CULTURES, textureCultures);
            Shader.SetGlobalVector(CADRE, new Vector4(coin.x, coin.y, 1 / largeur, largeur));
            Shader.SetGlobalVector(GRILLE, new Vector4(cote, PORTEE_DU_DETAIL, 0, 0)); Shader.SetGlobalFloat(NETS, cheminsNets ? 1 : 0);
        }

        // Le même sol, où seul ce rectangle de points a changé : rien d'autre ne remonte à la carte graphique.
        public void Retoucher(in ReliefDuSite.Sol sol, RectInt zone)
        {
            if (sol.hauteurs != hauteurs || sol.masques.Length != n * n) throw new ArgumentException("retoucher : le sol posé, et des masques à sa maille, attendus");
            void Copier<T>(T[] source, Texture2D vers) where T : struct
            {
                var bout = new T[zone.width * zone.height]; for (int j = 0; j < zone.height; j++) Array.Copy(source, (zone.y + j) * n + zone.x, bout, j * zone.width, zone.width);
                var petit = new Texture2D(zone.width, zone.height, vers.format, false, true); petit.SetPixelData(bout, 0); petit.Apply(false, false);
                Graphics.CopyTexture(petit, 0, 0, 0, 0, zone.width, zone.height, vers, 0, 0, zone.x, zone.y); Destroy(petit);
            }
            Copier(sol.hauteurs, textureHauteur); Copier(sol.masques, textureMasques); Copier(sol.cultures, textureCultures);
        }

        // La hauteur du terrain, sans la neige ni les ornières ; la même que celle que dessine la grille.
        public float Hauteur(float x, float z)
        {
            float u = Mathf.Clamp((x - coin.x) / largeur * n - 0.5f, 0, n - 1.001f), v = Mathf.Clamp((z - coin.y) / largeur * n - 0.5f, 0, n - 1.001f);
            int i = (int)u, j = (int)v; float fu = u - i, fv = v - j;
            return Mathf.Lerp(Mathf.Lerp(hauteurs[j * n + i], hauteurs[j * n + i + 1], fu), Mathf.Lerp(hauteurs[(j + 1) * n + i], hauteurs[(j + 1) * n + i + 1], fu), fv);
        }

        // Ce qu'on a sous les pieds : le terrain, ou la roche qui le recouvre.
        public float Dessus(float x, float z)
        {
            float h = Hauteur(x, z); if (roches == null) return h;
            int i = Mathf.Clamp((int)((x - coin.x) / largeur * n), 0, n - 1), j = Mathf.Clamp((int)((z - coin.y) / largeur * n), 0, n - 1); float efface = roches[j * n + i].Efface; return efface > 0 ? h + efface + 1 : h;
        }

        // Les anneaux suivent la caméra, chacun calé sur deux de ses mailles : ses sommets tombent toujours sur les mêmes
        // points du monde, et le terrain ne frémit pas quand on avance.
        public void Suivre(Vector3 camera)
        {
            float dessus = Mathf.Max(0, camera.y - Hauteur(camera.x, camera.z));
            for (int k = 0; k < anneaux.Count; k++)
            {
                float maille = MAILLE * (1 << k), pas = maille * 2;
                anneaux[k].position = new Vector3(Mathf.Round(camera.x / pas) * pas, 0, Mathf.Round(camera.z / pas) * pas);
                // Vu de haut, un anneau dont la maille ne ferait pas deux pixels ne sert à rien : le suivant se referme.
                bool utile = k == anneaux.Count - 1 || maille > dessus * 0.0022f;
                bool centre = utile && (k == 0 || MAILLE * (1 << (k - 1)) <= dessus * 0.0022f);
                var filtre = anneaux[k].GetComponent<MeshFilter>();
                var voulu = centre ? plein : troue;
                if (filtre.sharedMesh != voulu) filtre.sharedMesh = voulu;
                if (anneaux[k].gameObject.activeSelf != utile) anneaux[k].gameObject.SetActive(utile);
            }
        }

        // Une grille de COTE mailles d'un mètre, centrée ; trouée, il lui manque ce que couvre l'anneau d'en dessous, moins
        // deux mailles de recouvrement.
        static Mesh Grille(bool troue)
        {
            int m = COTE, demi = m / 2, creux = m / 4 - 2;
            var points = new Vector3[(m + 1) * (m + 1)];
            for (int j = 0; j <= m; j++) for (int i = 0; i <= m; i++) points[j * (m + 1) + i] = new Vector3(i - demi, 0, j - demi);
            var t = new List<int>(m * m * 6);
            for (int j = 0; j < m; j++)
                for (int i = 0; i < m; i++)
                {
                    if (troue && i - demi >= -creux && i - demi < creux && j - demi >= -creux && j - demi < creux) continue;
                    int a = j * (m + 1) + i, b = a + 1, c = a + m + 1, d = c + 1;
                    // La diagonale alterne : les pentes ne prennent pas toutes le même pli.
                    if (((i + j) & 1) == 0) { t.Add(a); t.Add(c); t.Add(d); t.Add(a); t.Add(d); t.Add(b); }
                    else { t.Add(a); t.Add(c); t.Add(b); t.Add(b); t.Add(c); t.Add(d); }
                }
            var maillage = new Mesh { name = troue ? "Anneau du sol" : "Centre du sol", indexFormat = IndexFormat.UInt32 };
            maillage.SetVertices(points); maillage.SetTriangles(t, 0, false);
            maillage.bounds = new Bounds(Vector3.zero, new Vector3(m + 4, 1e6f, m + 4));
            maillage.UploadMeshData(true);
            return maillage;
        }

        void OnDestroy()
        {
            foreach (var o in new UnityEngine.Object[] { materiau, textureHauteur, textureMasques, textureCultures, plein, troue }) if (o != null) Destroy(o);
        }
    }
}
