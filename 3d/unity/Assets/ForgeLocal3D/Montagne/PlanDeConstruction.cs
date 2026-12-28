using System.Collections.Generic;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Le mode construction : le sol se teinte de ce que le monde en dit — libre, trop raide, dans l'eau ou déjà pris — et chaque
    // parcelle montre son contour, les libres en clair. Le terrain vient de `/site`, case par case ; ici on ne juge de rien.
    public sealed class PlanDeConstruction : MonoBehaviour
    {
        const int N = 1000;                              // une case tous les deux mètres
        static readonly Color32 LIBRE = new Color32(236, 214, 120, 235), PRISE = new Color32(230, 226, 214, 90), CHOISIE = new Color32(226, 92, 34, 255), SURVOLEE = new Color32(255, 247, 222, 255);
        static readonly int SOL = Shader.PropertyToID("_SolABatir"), FORCE = Shader.PropertyToID("_SolConstruire");

        Texture2D image; Color32[] cases, fond; Mesh traits; Material materiau; MeshRenderer rendu; Contour choisi, survole; SiteLu site; float force, voulue;
        System.Func<float, float, float> sol;
        public bool Montre => voulue > 0;

        public void Preparer(ReglagesDeMontagne reglages, SiteLu site, System.Func<float, float, float> sol)
        {
            this.site = site; this.sol = sol; image = new Texture2D(N, N, TextureFormat.RGBA32, false, true) { name = "Sol à bâtir", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear }; cases = new Color32[N * N];
            materiau = new Material(reglages.shaderTrait) { name = "Contours des parcelles" }; materiau.SetFloat("_Large", 1); materiau.SetFloat("_Cache", 0.16f); traits = new Mesh { name = "Contours des parcelles", indexFormat = IndexFormat.UInt32 };
            gameObject.AddComponent<MeshFilter>().sharedMesh = traits; rendu = gameObject.AddComponent<MeshRenderer>(); rendu.sharedMaterial = materiau; rendu.shadowCastingMode = ShadowCastingMode.Off; rendu.enabled = false;
            survole = new Contour(this, "Contour survolé", SURVOLEE, 2.2f, 0.35f); choisi = new Contour(this, "Contour choisi", CHOISIE, 2.8f, 0.5f);
            Shader.SetGlobalTexture(SOL, image); Shader.SetGlobalFloat(FORCE, 0);
        }

        // Ce qui est pris : les cours des lots bâtis, les rues, la place, la forteresse. `libre` dit d'un lot s'il attend une maison.
        public void Refaire(System.Func<LotDuSite, bool> libre)
        {
            float pas = site.Pas * (site.Cote - 1) / N; int m = site.Terrain.Length;
            if (fond == null)
            {
                fond = new Color32[N * N];
                for (int j = 0; j < N; j++)
                    for (int i = 0; i < N; i++)
                    {
                        char t = site.Terrain[math.min(m - 1, (int)((j + 0.5f) * pas / site.PasDuTerrain))][math.min(m - 1, (int)((i + 0.5f) * pas / site.PasDuTerrain))];
                        fond[j * N + i] = t == '1' ? new Color32(255, 0, 0, 0) : t == '0' ? new Color32(0, 255, 0, 0) : new Color32(0, 0, 0, 0);
                    }
            }
            System.Array.Copy(fond, cases, cases.Length);
            void Prendre(Vector2 p) { int i = (int)((p.x - site.Coin.x) / pas), j = (int)((p.y - site.Coin.y) / pas); if (i >= 0 && j >= 0 && i < N && j < N) cases[j * N + i] = new Color32(0, 0, 255, 0); }
            void Long(Vector2 a, Vector2 b, float demi)
            {
                Vector2 d = (b - a).normalized, c = new Vector2(-d.y, d.x); float l = Vector2.Distance(a, b);
                for (float s = 0; s <= l; s += pas * 0.5f) for (float w = -demi; w <= demi; w += pas * 0.5f) Prendre(a + d * s + c * w);
            }
            foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) Long(r.Axe[i], r.Axe[i + 1], r.LargeurM / 2);
            foreach (var l in site.Lots) if (!libre(l)) { Vector2 v = l.VersLeFond * (l.Fond / 2); Long(l.A + v, l.B + v, l.Fond / 2); }
            Emplir(site.Place, Prendre, pas);
            image.SetPixels32(cases); image.Apply(false, false);
            Tracer(libre);
        }

        static void Emplir(Vector2[] c, System.Action<Vector2> prendre, float pas)
        {
            Vector2 bas = c[0], haut = c[0]; foreach (var p in c) { bas = Vector2.Min(bas, p); haut = Vector2.Max(haut, p); }
            for (float y = bas.y; y < haut.y; y += pas * 0.5f) for (float x = bas.x; x < haut.x; x += pas * 0.5f)
            {
                bool dedans = false; for (int i = 0, k = c.Length - 1; i < c.Length; k = i++) if (c[i].y > y != c[k].y > y && x < (c[k].x - c[i].x) * (y - c[i].y) / (c[k].y - c[i].y) + c[i].x) dedans = !dedans;
                if (dedans) prendre(new Vector2(x, y));
            }
        }

        // Un trait est un ruban collé au sol ; le shader lui garde une épaisseur lisible à toute distance.
        sealed class Ruban
        {
            readonly List<Vector3> points = new List<Vector3>(); readonly List<Vector4> cotes = new List<Vector4>(); readonly List<Color32> teintes = new List<Color32>(); readonly List<int> t = new List<int>(); readonly System.Func<float, float, float> sol;
            public Ruban(System.Func<float, float, float> sol) { this.sol = sol; }
            public void Trait(Vector2 a, Vector2 b, Color32 c)
            {
                int n = Mathf.Max(1, Mathf.CeilToInt(Vector2.Distance(a, b) / 3)); Vector2 d = (b - a).normalized, w = new Vector2(-d.y, d.x);
                for (int i = 0; i <= n; i++)
                {
                    Vector2 p = Vector2.Lerp(a, b, i / (float)n); var q = new Vector3(p.x, sol(p.x, p.y) + 0.22f, p.y);
                    for (int k = -1; k <= 1; k += 2) { points.Add(q); cotes.Add(new Vector4(w.x * k, w.y * k, k, 0)); teintes.Add(c); }
                    if (i > 0) { int s = points.Count - 4; t.Add(s); t.Add(s + 1); t.Add(s + 2); t.Add(s + 1); t.Add(s + 3); t.Add(s + 2); }
                }
            }
            public void Finir(Mesh m) { m.Clear(); m.indexFormat = IndexFormat.UInt32; m.SetVertices(points); m.SetUVs(0, cotes); m.SetColors(teintes); m.SetTriangles(t, 0, true); }
        }

        // Le contour d'une seule chose, d'une seule teinte : ce que le joueur a choisi, ou ce que montre sa souris. `large` : en fois le trait d'une parcelle ; `cache` : ce qui s'en devine derrière un mur.
        sealed class Contour
        {
            readonly PlanDeConstruction plan; readonly Mesh mesh; readonly Material trait; readonly MeshRenderer rendu; readonly Color32 teinte;
            public Contour(PlanDeConstruction plan, string nom, Color32 teinte, float large, float cache)
            {
                this.plan = plan; this.teinte = teinte; trait = new Material(plan.materiau) { name = nom }; trait.SetFloat("_Force", 1); trait.SetFloat("_Large", large); trait.SetFloat("_Cache", cache); trait.SetFloat("_Encre", 1); mesh = new Mesh { name = nom }; var go = new GameObject(nom); go.transform.SetParent(plan.transform, false);
                go.AddComponent<MeshFilter>().sharedMesh = mesh; rendu = go.AddComponent<MeshRenderer>(); rendu.sharedMaterial = trait; rendu.shadowCastingMode = ShadowCastingMode.Off; rendu.enabled = false;
            }
            public void Montrer(List<Vector2[]> lignes)
            {
                rendu.enabled = lignes != null; if (lignes == null) return; var r = new Ruban(plan.sol); foreach (var ligne in lignes) for (int i = 0; i + 1 < ligne.Length; i++) r.Trait(ligne[i], ligne[i + 1], teinte); r.Finir(mesh);
            }
            public void Detruire() { Destroy(mesh); Destroy(trait); }
        }

        void Tracer(System.Func<LotDuSite, bool> libre)
        {
            var r = new Ruban(sol);
            foreach (var l in site.Lots)
            {
                if (!site.Parties.Contains(l.Quartier) && l.Quartier == "village") continue;
                bool vide = libre(l); var c = vide ? LIBRE : PRISE; Vector2 v = l.VersLeFond;
                Vector2 a = l.A, b = l.B, d = l.B + v * l.Fond, e = l.A + v * l.Fond; r.Trait(a, b, c); r.Trait(b, d, c); r.Trait(d, e, c); r.Trait(e, a, c);
                if (vide) r.Trait(l.A + v * l.Profondeur, l.B + v * l.Profondeur, new Color32(c.r, c.g, c.b, 120)); // jusqu'où viendrait la maison
            }
            r.Finir(traits);
        }

        public void Montrer(bool oui) { voulue = oui ? 1 : 0; }
        public void MontrerTout() { voulue = force = 1; Poser(); }
        // Entoure ce que le joueur a choisi, en mode construction ou non ; nul, plus rien.
        public void Choisir(List<Vector2[]> lignes) => choisi.Montrer(lignes);
        // Entoure ce que montre la souris ; nul, plus rien.
        public void Survoler(List<Vector2[]> lignes) => survole.Montrer(lignes);

        void Update() { if (Mathf.Approximately(force, voulue)) return; force = Mathf.MoveTowards(force, voulue, Time.unscaledDeltaTime * 3.5f); Poser(); }
        void Poser() { Shader.SetGlobalFloat(FORCE, Mathf.SmoothStep(0, 1, force)); materiau.SetFloat("_Force", force); rendu.enabled = force > 0; }

        void OnDestroy() { Shader.SetGlobalFloat(FORCE, 0); choisi?.Detruire(); survole?.Detruire(); foreach (var o in new Object[] { image, traits, materiau }) if (o != null) Destroy(o); }
    }
}
