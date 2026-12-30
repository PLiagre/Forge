using System;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Forge.Montagne
{
    // La lumière de la ville de montagne : le soleil, le ciel photographié et l'ambiante qu'il verse, la brume, la pellicule,
    // et les valeurs de saison que lisent tous les shaders. `Appliquer` pose un état entier ; rien ici ne décide de la date.
    public sealed class Ambiance : MonoBehaviour
    {
        static readonly int NEIGE = Shader.PropertyToID("_MontNeige"), SAISON = Shader.PropertyToID("_MontSaison"), VENT = Shader.PropertyToID("_MontVent"), BRUIT = Shader.PropertyToID("_MontBruit"), ARBRES = Shader.PropertyToID("_MontArbres"), IMAGE = Shader.PropertyToID("_MontImage"), CHAMPS = Shader.PropertyToID("_MontChamps"), TERRES = Shader.PropertyToID("_MontTerres"), NAPPE = Shader.PropertyToID("_BrumeNappe");
        static readonly int BRUME = Shader.PropertyToID("_BrumeCouleur"), HALO = Shader.PropertyToID("_BrumeSoleil"), FORME = Shader.PropertyToID("_BrumeForme"), VERS = Shader.PropertyToID("_BrumeDirection");

        const float NAPPE_PLEINE = 0.011f, HAUTEUR_DE_LA_NAPPE = 5.5f; // la brume du matin : densité par mètre au plus bas, mètres où elle tombe au tiers

        public Light Soleil { get; private set; }
        public Saison Actuelle { get; private set; }
        public float AltitudeDuSol { get; set; }

        ReglagesDeMontagne.CielPhotographie hiver, automne;
        const int COTE_DU_REFLET = 32;
        Material ciel; Texture2D bruit; Cubemap reflet; Volume volume; VolumeProfile profil;
        ColorAdjustments couleurs; WhiteBalance blanc; float habitude, dernierReflet; Saison refletee;

        public void Preparer(ReglagesDeMontagne reglages)
        {
            hiver = reglages.Ciel("hiver"); automne = reglages.Ciel("automne");
            ciel = new Material(reglages.shaderCiel) { name = "Ciel de montagne" };
            ciel.SetTexture("_CielA", hiver.image); ciel.SetTexture("_CielB", automne.image);
            bruit = Bruiter(256);
            Shader.SetGlobalTexture(BRUIT, bruit);
            var go = new GameObject("Soleil"); go.transform.SetParent(transform, false);
            Soleil = go.AddComponent<Light>();
            Soleil.type = LightType.Directional; Soleil.shadows = LightShadows.Soft; Soleil.shadowStrength = 1;
            go.AddComponent<UniversalAdditionalLightData>().softShadowQuality = SoftShadowQuality.Medium;
            var image = new GameObject("Pellicule"); image.transform.SetParent(transform, false);
            volume = image.AddComponent<Volume>(); volume.isGlobal = true; volume.priority = 10;
            // Lire `profile` après `sharedProfile` en fait une copie entière : régler la saison ne touche pas l'asset.
            volume.sharedProfile = reglages.image; profil = volume.profile;
            if (!profil.TryGet(out couleurs)) couleurs = profil.Add<ColorAdjustments>(true);
            if (!profil.TryGet(out blanc)) blanc = profil.Add<WhiteBalance>(true);
        }

        public void Appliquer(in Saison s)
        {
            Actuelle = s;
            Shader.SetGlobalVector(NEIGE, new Vector4(s.couverture, s.epaisseur, s.fonte, s.givre));
            Shader.SetGlobalVector(SAISON, new Vector4(s.humidite, s.feuilles, s.verdeur, s.fenetres));
            Shader.SetGlobalVector(ARBRES, new Vector4(s.feuillage, s.verdure, s.givre, s.branches));
            Shader.SetGlobalVector(CHAMPS, new Vector4(s.epis, s.blondeur, s.moisson, s.labours)); Shader.SetGlobalVector(TERRES, new Vector4(s.fleurs, s.tonte, s.pleine, 0));
            Souffler();

            // Le soleil vient d'où l'image du ciel est claire : on tourne le ciel, pas la lumière.
            Quaternion vers = Quaternion.Euler(s.elevation, s.azimut + 180, 0);
            Soleil.transform.rotation = vers;
            Soleil.color = s.soleil; Soleil.intensity = s.force;
            ciel.SetFloat("_Fondu", s.ciel); ciel.SetFloat("_Clarte", s.clarteDuCiel);
            ciel.SetFloat("_TourA", hiver.lueur - 180 - s.azimut); ciel.SetFloat("_TourB", automne.lueur - 180 - s.azimut);
            RenderSettings.skybox = ciel; RenderSettings.sun = Soleil; RenderSettings.fog = false;
            RenderSettings.ambientMode = AmbientMode.Custom; RenderSettings.ambientIntensity = 1;
            RenderSettings.ambientProbe = LumiereDuCiel(s, out Vector3 renvoi);
            // Une saison qui glisse change à chaque image ; son reflet, coûteux, la suit trois fois par seconde. Une saison qui saute l'a
            // tout de suite.
            if (reflet == null || Time.unscaledTime - dernierReflet > 0.3f || Mathf.Abs(s.ciel - refletee.ciel) + Mathf.Abs(s.couverture - refletee.couverture) + Mathf.Abs(s.elevation - refletee.elevation) / 20 > 0.06f) { Refleter(s, renvoi); refletee = s; dernierReflet = Time.unscaledTime; }
            RenderSettings.defaultReflectionMode = DefaultReflectionMode.Custom; RenderSettings.customReflectionTexture = reflet; RenderSettings.reflectionIntensity = 1;

            Vector3 soleil = -(vers * Vector3.forward);
            Shader.SetGlobalVector(BRUME, s.brume); Shader.SetGlobalVector(HALO, new Vector4(s.halo.r, s.halo.g, s.halo.b, s.etroitesse));
            Shader.SetGlobalVector(FORME, new Vector4(s.densite, s.chute, AltitudeDuSol, s.fond)); Shader.SetGlobalVector(NAPPE, new Vector4(s.nappe * NAPPE_PLEINE, HAUTEUR_DE_LA_NAPPE, AltitudeDuSol + 1, 0)); Shader.SetGlobalVector(VERS, new Vector4(soleil.x, soleil.y, soleil.z, s.opacite));

            couleurs.postExposure.Override(s.exposition + habitude); couleurs.contrast.Override(s.contraste); couleurs.saturation.Override(s.saturation);
            blanc.temperature.Override(s.chaleur);
        }

        // L'œil s'habitue : au fond d'une rue l'image s'éclaircit, sur un toit elle revient. `ouverture` est la part de ciel que
        // voit la caméra ; `duree` le temps passé depuis la dernière fois, 0 pour y être tout de suite.
        public void Accommoder(float ouverture, float duree)
        {
            float cible = 0.75f * (1 - Mathf.Clamp01(ouverture));
            habitude = duree <= 0 ? cible : Mathf.Lerp(habitude, cible, 1 - Mathf.Exp(-duree / 0.6f));
            couleurs.postExposure.Override(Actuelle.exposition + habitude);
        }

        public const float VENT_X = 0.8f, VENT_Z = 0.6f; // vers où souffle le vent, qui ne tourne pas
        void Update() => Souffler();
        void Souffler() { Shader.SetGlobalVector(VENT, new Vector4(VENT_X, VENT_Z, Actuelle.vent, Time.time)); Shader.SetGlobalFloat(IMAGE, Time.frameCount % 64); }

        // La lumière du ciel en harmoniques sphériques : la somme de ses quartiers, tournés comme son image, plus ce que le sol
        // renvoie de ce qu'il reçoit.
        SphericalHarmonicsL2 LumiereDuCiel(in Saison s, out Vector3 renvoi)
        {
            var sh = new SphericalHarmonicsL2(); Vector3 recu = Vector3.zero;
            foreach (var (c, part) in new[] { (hiver, 1 - s.ciel), (automne, s.ciel) })
            {
                if (part < 0.001f) continue;
                for (int j = 0; j < 6; j++)
                    for (int i = 0; i < 12; i++)
                    {
                        float bas = j * 15 * Mathf.Deg2Rad, haut = (j + 1) * 15 * Mathf.Deg2Rad, el = (bas + haut) / 2;
                        float angle = Mathf.PI / 6 * (Mathf.Sin(haut) - Mathf.Sin(bas)); // l'angle solide du quartier
                        // L'azimut du monde de ce quartier : l'image place le soleil à `lueur`, le monde à `azimut`.
                        float az = ((i + 0.5f) * 30 - c.lueur + s.azimut) * Mathf.Deg2Rad;
                        var d = new Vector3(Mathf.Sin(az) * Mathf.Cos(el), Mathf.Sin(el), Mathf.Cos(az) * Mathf.Cos(el));
                        int q = (j * 12 + i) * 3;
                        Vector3 l = new Vector3(c.quartiers[q], c.quartiers[q + 1], c.quartiers[q + 2]) * (part * s.clarteDuCiel * angle / Mathf.PI);
                        Verser(ref sh, d, l); recu += l * d.y;
                    }
            }
            recu += new Vector3(s.soleil.r, s.soleil.g, s.soleil.b) * (s.force * Mathf.Sin(s.elevation * Mathf.Deg2Rad) * 0.6f);
            renvoi = Vector3.Scale(recu, new Vector3(s.sol.r, s.sol.g, s.sol.b));
            for (int k = 0; k < 3; k++) { sh[k, 0] += renvoi[k] / 2; sh[k, 1] -= renvoi[k] / 2; }
            return sh;
        }

        // Ce qu'un sol mouillé, une ardoise ou une vitre reflètent : le ciel, à la finesse de ses quartiers, et sous l'horizon la
        // lumière que le sol renvoie. Les surfaces rugueuses en lisent les réductions.
        void Refleter(in Saison s, Vector3 renvoi)
        {
            const int n = COTE_DU_REFLET;
            if (reflet == null) reflet = new Cubemap(n, TextureFormat.RGBAHalf, true) { name = "Reflet du ciel", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Trilinear };
            var pixels = new Color[n * n];
            for (int face = 0; face < 6; face++)
            {
                for (int j = 0; j < n; j++)
                    for (int i = 0; i < n; i++)
                    {
                        float u = (i + 0.5f) / n * 2 - 1, v = (j + 0.5f) / n * 2 - 1;
                        Vector3 d = (face switch { 0 => new Vector3(1, -v, -u), 1 => new Vector3(-1, -v, u), 2 => new Vector3(u, 1, v), 3 => new Vector3(u, -1, -v), 4 => new Vector3(u, -v, 1), _ => new Vector3(-u, -v, -1) }).normalized;
                        Vector3 haut = (Quartier(hiver, s, d) * (1 - s.ciel) + Quartier(automne, s, d) * s.ciel) * s.clarteDuCiel;
                        Vector3 l = Vector3.Lerp(renvoi, haut, Mathf.SmoothStep(0, 1, d.y * 6 + 0.5f));
                        pixels[j * n + i] = new Color(l.x, l.y, l.z, 1);
                    }
                reflet.SetPixels(pixels, (CubemapFace)face);
            }
            reflet.Apply(true, false);
        }

        // La clarté du ciel dans une direction, entre ses quatre quartiers les plus proches.
        static Vector3 Quartier(ReglagesDeMontagne.CielPhotographie c, in Saison s, Vector3 d)
        {
            float a = Mathf.Repeat((Mathf.Atan2(d.x, d.z) * Mathf.Rad2Deg + c.lueur - s.azimut) / 30 - 0.5f, 12), e = Mathf.Clamp(Mathf.Asin(Mathf.Clamp(d.y, -1, 1)) * Mathf.Rad2Deg / 15 - 0.5f, 0, 4.999f);
            int i = (int)a, j = (int)e; float fa = a - i, fe = e - j;
            Vector3 L(int x, int y) { int q = (y * 12 + x % 12) * 3; return new Vector3(c.quartiers[q], c.quartiers[q + 1], c.quartiers[q + 2]); }
            return Vector3.Lerp(Vector3.Lerp(L(i, j), L(i + 1, j), fa), Vector3.Lerp(L(i, j + 1), L(i + 1, j + 1), fa), fe);
        }

        // Une lumière parallèle venue de `d`, en harmoniques d'ordre deux, dans la disposition de Unity : l'éclairement d'une
        // surface de normale n vaut l × max(0, n·d), à l'approximation près.
        public static void Verser(ref SphericalHarmonicsL2 sh, Vector3 d, Vector3 l)
        {
            for (int k = 0; k < 3; k++)
            {
                sh[k, 0] += l[k] * 0.25f;
                sh[k, 1] += l[k] * d.y * 0.5f; sh[k, 2] += l[k] * d.z * 0.5f; sh[k, 3] += l[k] * d.x * 0.5f;
                sh[k, 4] += l[k] * d.x * d.y * 0.9375f; sh[k, 5] += l[k] * d.y * d.z * 0.9375f; sh[k, 7] += l[k] * d.z * d.x * 0.9375f;
                sh[k, 6] += l[k] * (3 * d.z * d.z - 1) * 0.078125f; sh[k, 8] += l[k] * (d.x * d.x - d.y * d.y) * 0.234375f;
            }
        }

        // Quatre bruits de valeurs raccordables, lissés, étalés de 0 à 1 autour de 0,5 : 8, 24, 64 et 256 mailles par carreau.
        static Texture2D Bruiter(int n)
        {
            var pixels = new Color32[n * n]; int[] mailles = { 8, 24, 64, 256 };
            var tirage = new System.Random(1400);
            for (int canal = 0; canal < 4; canal++)
            {
                var v = new float[n * n]; float amplitude = 1, bas = float.MaxValue, haut = float.MinValue;
                for (int octave = 0; octave < 3; octave++)
                {
                    int m = Math.Min(mailles[canal] << octave, n); var g = new float[m * m];
                    for (int i = 0; i < g.Length; i++) g[i] = (float)tirage.NextDouble();
                    for (int y = 0; y < n; y++)
                        for (int x = 0; x < n; x++)
                        {
                            float fx = (float)x * m / n, fy = (float)y * m / n; int ix = (int)fx, iy = (int)fy; fx -= ix; fy -= iy;
                            fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy);
                            float a = g[iy % m * m + ix % m], b = g[iy % m * m + (ix + 1) % m], c = g[(iy + 1) % m * m + ix % m], d = g[(iy + 1) % m * m + (ix + 1) % m];
                            v[y * n + x] += amplitude * Mathf.Lerp(Mathf.Lerp(a, b, fx), Mathf.Lerp(c, d, fx), fy);
                        }
                    amplitude *= 0.5f;
                }
                foreach (float x in v) { bas = Mathf.Min(bas, x); haut = Mathf.Max(haut, x); }
                float milieu = (bas + haut) / 2, demi = (haut - bas) / 2;
                for (int i = 0; i < v.Length; i++) pixels[i][canal] = (byte)Mathf.Clamp((0.5f + (v[i] - milieu) / demi * 0.56f) * 255, 0, 255);
            }
            var t = new Texture2D(n, n, TextureFormat.RGBA32, true, true) { name = "Bruit de montagne", wrapMode = TextureWrapMode.Repeat, filterMode = FilterMode.Trilinear, anisoLevel = 2 };
            t.SetPixels32(pixels); t.Apply(true, true);
            return t;
        }

        void OnDestroy()
        {
            if (ciel != null) Destroy(ciel);
            if (bruit != null) Destroy(bruit);
            if (reflet != null) { if (RenderSettings.customReflectionTexture == reflet) RenderSettings.customReflectionTexture = null; Destroy(reflet); }
        }
    }
}
