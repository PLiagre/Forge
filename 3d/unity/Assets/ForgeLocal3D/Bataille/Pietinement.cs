using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;

namespace Forge.Bataille
{
    // La trace d'une armée sur la terre : là où elle passe et se bat, l'herbe se couche, puis la boue paraît ; là où l'on tombe, le sol se tache. Une image
    // du champ vu du ciel, que chaque homme marque en marchant ; le sol et l'herbe la lisent (`SolDeMontagne.hlsl`).
    public sealed class Pietinement : MonoBehaviour
    {
        public const float MARGE = 120; const float RYTHME = 0.12f; const int COTE = 2048;
        static readonly int IMAGE = Shader.PropertyToID("_Pietine"), CADRE = Shader.PropertyToID("_PietineCadre"), MARQUES = Shader.PropertyToID("_Marques"), ICI = Shader.PropertyToID("_CadreDesMarques");

        Material materiau; RenderTexture image; GraphicsBuffer tampon; float4[] marques; CommandBuffer ordres; float attend; Vector4 cadre;
        public Texture Image => image;

        public void Preparer(Shader shader, Vector2 champ, int hommes)
        {
            Rendre(); if (shader == null) throw new System.InvalidOperationException("un champ qu'aucun pas ne marque : refaire les réglages de la bataille"); materiau = new Material(shader) { hideFlags = HideFlags.DontSave }; Vector2 large = champ + Vector2.one * 2 * MARGE;
            image = new RenderTexture(COTE, Mathf.CeilToInt(COTE * large.y / large.x / 8) * 8, 0, GraphicsFormat.R16G16_UNorm) { name = "Sol piétiné", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear, useMipMap = false }; image.Create();
            ordres = new CommandBuffer { name = "Piétinement" }; ordres.SetRenderTarget(image); ordres.ClearRenderTarget(false, true, Color.clear); Graphics.ExecuteCommandBuffer(ordres); marques = new float4[math.max(1, hommes)]; tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, marques.Length, 16);
            cadre = new Vector4(-large.x / 2, -large.y / 2, 1 / large.x, 1 / large.y); Shader.SetGlobalTexture(IMAGE, image); Shader.SetGlobalVector(CADRE, cadre); attend = 0;
        }

        // Huit fois par seconde de bataille, chacun marque l'endroit où il est : un marcheur peu, un cheval et une mêlée davantage.
        public void Marquer(HommesDeBataille hommes, float duree)
        {
            if (image == null) return; attend += duree; if (attend < RYTHME) return; float part = math.min(attend, 1); attend = 0; var tous = hommes.Tous; int n = 0;
            for (int i = 0; i < tous.Length; i++)
            {
                var h = tous[i]; if (h.etat == EtatDHomme.Absent) continue; float2 ecart = new float2(HommesDeBataille.Tirage(h.hasard, 41), HommesDeBataille.Tirage(h.hasard, 42)) - 0.5f; float large = 0.75f + 0.7f * HommesDeBataille.Tirage(h.hasard, 43); bool monte = h.corps >= Soldats.PREMIER_A_CHEVAL;
                if (h.etat == EtatDHomme.Tombe) { if (h.temps < 7) marques[n++] = new float4(h.ou, monte ? 1.6f : 1, -0.045f * part); continue; }
                float vite = math.length(h.elan), force = (monte ? 0.05f : 0.022f) * math.min(vite, 3) + (h.adversaire >= 0 ? 0.014f : 0); if (force > 0.004f) marques[n++] = new float4(h.ou + ecart, (monte ? 1.15f : 0.8f) * large, force * part);
            }
            Frapper(n);
        }

        // Efface le champ, puis y remet ce que les troupes y ont laissé jusqu'à ce pas : par larges marques le long de leurs chemins, et le sang des morts.
        public void Refaire(Film film, HommesDeBataille hommes)
        {
            if (image == null) return; ordres.Clear(); ordres.SetRenderTarget(image); ordres.ClearRenderTarget(false, true, Color.clear); Graphics.ExecuteCommandBuffer(ordres); attend = 0; const int PAR_PAS = 12; const float RAYON = 2.6f, ETALE = 0.10f; int n = 0; var alea = new Unity.Mathematics.Random(99); var tous = hommes.Tous;
            for (int i = 0; i < tous.Length; i++) { var h = tous[i]; if (h.etat == EtatDHomme.Tombe) Poser(new float4(h.ou, h.corps >= Soldats.PREMIER_A_CHEVAL ? 1.6f : 1, -0.32f)); }
            for (int k = 0; k <= film.Dernier && k * film.PasS <= film.Temps; k++)
                for (int i = 0; i < film.Bataille.Troupes.Length; i++)
                {
                    var t = film.Pas(k).Troupes[i]; if (t.Hommes == 0 || t.Lieu != LieuDeTroupe.Dehors) continue; var avant = film.Pas(math.max(0, k - 1)).Troupes[i]; float2 ici = new float2(t.Place.x, t.Place.y), la = new float2(avant.Place.x, avant.Place.y); float vite = math.distance(ici, la) / film.PasS; bool monte = film.Bataille.Troupes[i].Arme == ArmeDeTroupe.Cavaliers;
                    // Avant le premier pas, elles se sont rangées là : leur place est déjà foulée.
                    float force = ((monte ? 0.05f : 0.022f) * math.min(vite, 3) + (t.Attitude == Attitude.Melee ? 0.006f : 0)) * film.PasS + (k == 0 ? monte ? 0.5f : 0.3f : 0); if (force < 0.01f) continue; force *= t.Hommes * ETALE / PAR_PAS;
                    for (int j = 0; j < PAR_PAS; j++) Poser(new float4(Rangs.AuMonde(new float2(alea.NextFloat(-0.5f, 0.5f) * t.Front, alea.NextFloat(-0.5f, 0.5f) * (t.Profondeur + 1)), math.lerp(la, ici, alea.NextFloat()), new float2(t.Face.x, t.Face.y)), RAYON, force));
                }
            Frapper(n); void Poser(float4 m) { marques[n++] = m; if (n == marques.Length) { Frapper(n); n = 0; } }
        }
        void Frapper(int n) { if (n == 0) return; tampon.SetData(marques, 0, 0, n); materiau.SetBuffer(MARQUES, tampon); materiau.SetVector(ICI, cadre); ordres.Clear(); ordres.SetRenderTarget(image); ordres.DrawProcedural(Matrix4x4.identity, materiau, 0, MeshTopology.Triangles, 6, n); Graphics.ExecuteCommandBuffer(ordres); }

        void Rendre()
        {
            Shader.SetGlobalVector(CADRE, Vector4.zero); tampon?.Dispose(); tampon = null; ordres?.Dispose(); ordres = null; if (materiau != null) Destroy(materiau); if (image != null) { image.Release(); Destroy(image); image = null; }
        }
        void OnDestroy() => Rendre();
    }
}
