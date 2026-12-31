using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne.Destruction
{
    // Gestionnaire des effets visuels HDR (explosions, boules de feu, ondes de choc, nuages de poussière,
    // fumée noire, étincelles incandescentes, éclats physiques, impacts de balles persistants), de la
    // secousse de caméra et des bruitages procéduraux.
    public sealed class EffetsDestruction : MonoBehaviour
    {
        public static EffetsDestruction Instance { get; private set; }

        Material matFumee, matFeu, matOnde, matImpact;
        Mesh quadUnite;
        readonly List<(Light lumiere, float intensiteInit, float age, float duree)> flashs = new List<(Light, float, float, float)>();
        readonly List<(Transform anneau, MeshRenderer rendu, MaterialPropertyBlock bloc, float rMin, float rMax, float age, float duree, Color couleur)> ondes =
            new List<(Transform, MeshRenderer, MaterialPropertyBlock, float, float, float, float, Color)>();
        readonly Dictionary<(byte, bool), Mesh[]> cacheBlocs = new Dictionary<(byte, bool), Mesh[]>();
        readonly List<UnityEngine.Object> aDetruire = new List<UnityEngine.Object>();

        AudioClip sonCanon, sonExplosion, sonBalle, sonCatapulte, sonPierre, sonBois;
        float secousseIntensite;
        float secoussePhase;
        static readonly int PROP_COULEUR = Shader.PropertyToID("_Couleur");

        public Vector3 DecallageCameraSecousse { get; private set; }
        public Vector3 RotationCameraSecousse { get; private set; }

        public void Preparer(Shader shaderEffet)
        {
            if (shaderEffet == null) throw new ArgumentNullException(nameof(shaderEffet));
            Instance = this;

            matFumee = CreerMateriau(shaderEffet, "Destruction_Fumee", 0f, 0.9f, BlendMode.SrcAlpha, BlendMode.OneMinusSrcAlpha);
            matFeu = CreerMateriau(shaderEffet, "Destruction_Feu", 1f, 0.55f, BlendMode.One, BlendMode.One);
            matOnde = CreerMateriau(shaderEffet, "Destruction_Onde", 2f, 0.45f, BlendMode.SrcAlpha, BlendMode.One);
            matImpact = CreerMateriau(shaderEffet, "Destruction_Impact", 3f, 0f, BlendMode.SrcAlpha, BlendMode.OneMinusSrcAlpha);

            quadUnite = CreerQuad();
            aDetruire.Add(quadUnite);

            // Synthèse procédurale des sons en mémoire (44,1 kHz, sans fichier externe).
            sonCanon = SynthetiserBoom(0.85f, 72f, 0.35f, 11);
            sonExplosion = SynthetiserBoom(1.45f, 46f, 0.72f, 23);
            sonBalle = SynthetiserClaquement(0.22f, 1900f, 37);
            sonCatapulte = SynthetiserBoom(0.65f, 95f, 0.25f, 51);
            sonPierre = SynthetiserBruitChoc(0.55f, 240f, 67);
            sonBois = SynthetiserBruitChoc(0.38f, 620f, 83);
        }

        Material CreerMateriau(Shader s, string nom, float mode, float douceur, BlendMode src, BlendMode dst)
        {
            var m = new Material(s) { name = nom };
            m.SetFloat("_Mode", mode);
            m.SetFloat("_Douceur", douceur);
            m.SetFloat("_SrcBlend", (float)src);
            m.SetFloat("_DstBlend", (float)dst);
            m.SetColor("_Couleur", Color.white);
            aDetruire.Add(m);
            return m;
        }

        static Mesh CreerQuad()
        {
            var m = new Mesh { name = "QuadEffetDestruction" };
            m.vertices = new[] { new Vector3(-0.5f, -0.5f, 0), new Vector3(0.5f, -0.5f, 0), new Vector3(0.5f, 0.5f, 0), new Vector3(-0.5f, 0.5f, 0) };
            m.uv = new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(1, 1), new Vector2(0, 1) };
            m.triangles = new[] { 0, 2, 1, 0, 3, 2 };
            m.RecalculateNormals();
            m.RecalculateBounds();
            return m;
        }

        // Explosion complète à l'impact : flash HDR, boule de feu, onde de choc, fumée noire, poussière, étincelles et cratère.
        public void DeclencherExplosion(Vector3 pos, Vector3 normale, float rayon, Color couleurPoussiere, bool grosseDetonation, bool cratere = true)
        {
            float echelle = Mathf.Clamp(rayon / 4.5f, 0.45f, 2.4f);

            // 1. Flash lumineux HDR dynamique éclairant les façades et les débris en vol.
            CreerFlash(pos + normale * 0.4f, grosseDetonation ? 135f * echelle : 58f * echelle, rayon * 4.5f, grosseDetonation ? 0.58f : 0.28f);

            // 2. Onde de choc radiale au sol ou sur la façade.
            CreerOndeDeChoc(pos + normale * 0.12f, normale, 0.4f, rayon * (grosseDetonation ? 1.55f : 1.1f), grosseDetonation ? 0.34f : 0.22f,
                grosseDetonation ? new Color(2.4f, 1.35f, 0.55f, 0.88f) : new Color(0.95f, 0.85f, 0.68f, 0.72f));

            // 3. Boule de feu HDR explosive (toujours visible et lumineuse à l'impact d'un projectile lourd).
            if (grosseDetonation || rayon >= 2.0f)
            {
                CreerParticulesFeu(pos + normale * 0.35f, echelle * (grosseDetonation ? 1.55f : 0.92f), grosseDetonation ? 34 : 18);
            }

            // 4. Nuage de fumée noire + panache de poussière de maçonnerie.
            CreerNuageFumee(pos + normale * 0.3f, normale, echelle * 0.9f, couleurPoussiere, grosseDetonation);

            // 5. Gerbe d'étincelles incandescentes soumises à la gravité.
            CreerEtincelles(pos + normale * 0.15f, normale, grosseDetonation ? 65 : 30, 11f + rayon * 2.4f);

            // 6. Cratère noirci posé uniquement sur le sol (jamais flottant en l'air après rupture d'un mur).
            if (cratere && normale.y > 0.55f && pos.y <= TerrainDeSiege.Terrain(pos.x, pos.z) + 1.1f)
            {
                PoserMarqueImpact(pos, Vector3.up, Mathf.Clamp(rayon * 0.42f, 0.65f, 2.8f), null, couleurPoussiere);
            }

            // 7. Secousse caméra atténuée par la distance + son.
            AjouterSecousse(pos, grosseDetonation ? 1.15f * echelle : 0.52f * echelle);
            JouerAudio3D(grosseDetonation ? sonExplosion : sonCanon, pos, grosseDetonation ? 0.95f : 0.72f, UnityEngine.Random.Range(0.88f, 1.12f));
        }

        // Flash et fumée à la bouche d'un canon ou mortier au moment du tir.
        public void EffetDepartTir(Vector3 bouche, Vector3 direction, bool grosCalibre)
        {
            CreerFlash(bouche + direction * 0.3f, grosCalibre ? 55f : 24f, grosCalibre ? 14f : 8f, 0.16f);
            CreerParticulesFeu(bouche + direction * 0.2f, grosCalibre ? 0.45f : 0.22f, grosCalibre ? 8 : 4);
            CreerNuageFumee(bouche + direction * 0.4f, direction, grosCalibre ? 0.55f : 0.28f, new Color(0.72f, 0.72f, 0.74f, 0.75f), false);
            CreerEtincelles(bouche, direction, grosCalibre ? 18 : 8, grosCalibre ? 16f : 12f);
            JouerAudio3D(grosCalibre ? sonCanon : sonBalle, bouche, grosCalibre ? 0.78f : 0.45f, UnityEngine.Random.Range(0.92f, 1.10f));
        }

        // Impact sec d'une balle ou d'un ricochet : étincelles vives, nuage serré de poudre/pierre et claquement.
        public void EffetImpactBalle(Vector3 pos, Vector3 normale, Color couleurPoussiere)
        {
            CreerFlash(pos + normale * 0.08f, 16f, 5.5f, 0.08f);
            CreerEtincelles(pos + normale * 0.05f, normale, 10, 9.5f);
            EmettrePoussiereChoc(pos, normale, couleurPoussiere, 0.42f);
            JouerAudio3D(sonBalle, pos, 0.45f, UnityEngine.Random.Range(0.85f, 1.25f));
        }

        public void EffetTirCatapulte(Vector3 pos)
        {
            JouerAudio3D(sonCatapulte, pos, 0.65f, UnityEngine.Random.Range(0.9f, 1.08f));
        }

        // Qui lève lui-même la poussière d'un choc (où, vers où, sa couleur, sa force) ; nul, elle est de la fumée d'ici.
        public Action<Vector3, Vector3, Color, float> Souffle;

        // Un grand ouvrage qui s'écroule : un long grondement, et le fracas de ses pierres.
        public void EffetEcroulement(Vector3 pos, float force)
        {
            JouerAudio3D(sonExplosion, pos, 0.9f * force, 0.52f);
            JouerAudio3D(sonPierre, pos, 0.7f * force, 0.6f);
            JouerAudio3D(sonCanon, pos, 0.55f * force, 0.45f);
        }

        // Nuage de poussière de pierre/plâtre/bois au choc d'un bloc ou d'une balle.
        public void EmettrePoussiereChoc(Vector3 pos, Vector3 normale, Color couleur, float intensite)
        {
            if (Souffle != null) { Souffle(pos, normale, couleur, intensite); return; }
            if (matFumee == null) return;
            var go = new GameObject("PoussiereChoc");
            go.transform.SetParent(transform, false);
            go.transform.position = pos + normale * 0.1f;
            var ps = go.AddComponent<ParticleSystem>();
            var main = ps.main;
            main.duration = 0.25f;
            main.loop = false;
            main.startLifetime = new ParticleSystem.MinMaxCurve(0.8f + intensite * 0.8f, 1.6f + intensite * 1.4f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(1.2f * intensite, (4.5f + 2.5f * intensite));
            main.startSize = new ParticleSystem.MinMaxCurve(0.45f + intensite * 0.7f, 1.1f + intensite * 1.4f);
            main.startRotation = new ParticleSystem.MinMaxCurve(0f, 6.283f);
            main.startColor = new Color(couleur.r, couleur.g, couleur.b, Mathf.Clamp(0.45f + intensite * 0.35f, 0.3f, 0.82f));
            main.gravityModifier = -0.06f;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.stopAction = ParticleSystemStopAction.Destroy;

            var em = ps.emission;
            em.rateOverTime = 0;
            em.SetBursts(new[] { new ParticleSystem.Burst(0f, (short)Mathf.Clamp((int)(6 + intensite * 14), 5, 22)) });

            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Hemisphere;
            shape.radius = 0.25f + intensite * 0.6f;
            go.transform.rotation = Quaternion.FromToRotation(Vector3.forward, normale.sqrMagnitude > 1e-4f ? normale : Vector3.up);

            var sizeLife = ps.sizeOverLifetime;
            sizeLife.enabled = true;
            sizeLife.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(new Keyframe(0f, 0.55f), new Keyframe(0.35f, 1.15f), new Keyframe(1f, 2.2f)));

            var colLife = ps.colorOverLifetime;
            colLife.enabled = true;
            var grad = new Gradient();
            grad.SetKeys(
                new[] { new GradientColorKey(couleur, 0f), new GradientColorKey(couleur * 0.85f, 1f) },
                new[] { new GradientAlphaKey(0.85f, 0f), new GradientAlphaKey(0.55f, 0.45f), new GradientAlphaKey(0f, 1f) });
            colLife.color = grad;

            var drag = ps.limitVelocityOverLifetime;
            drag.enabled = true;
            drag.dampen = 0.14f;
            drag.limit = 1.6f;

            var pr = go.GetComponent<ParticleSystemRenderer>();
            pr.sharedMaterial = matFumee;
            pr.renderMode = ParticleSystemRenderMode.Billboard;
            ps.Play();
        }

        // Petits éclats physiques (pierre ou bois) projetés lors des impacts de balles et fractures.
        public void EmettreEclatsImpact(Vector3 pos, Vector3 normale, ProprietesMatiere prop, byte couche, Color32 teinte, Material matBati, int nombre)
        {
            if (matBati == null || nombre <= 0) return;
            bool allonge = prop.famille == FamilleMatiere.Bois;
            if (!cacheBlocs.TryGetValue((couche, allonge), out var variantes))
            {
                variantes = new Mesh[4];
                for (int k = 0; k < variantes.Length; k++)
                {
                    variantes[k] = DecoupeMaillage.CreerBlocIrregulier(couche, teinte, allonge ? 0.16f : 0.13f, (uint)(couche * 31 + k * 97 + 5), allonge);
                    aDetruire.Add(variantes[k]);
                }
                cacheBlocs[(couche, allonge)] = variantes;
            }

            for (int i = 0; i < nombre; i++)
            {
                var go = new GameObject("Eclat");
                go.transform.SetParent(transform, false);
                Vector3 dir = (normale + UnityEngine.Random.insideUnitSphere * 0.85f).normalized;
                if (dir.y < 0.05f) dir.y = UnityEngine.Random.Range(0.15f, 0.65f);
                go.transform.SetPositionAndRotation(pos + normale * 0.12f + UnityEngine.Random.insideUnitSphere * 0.12f, UnityEngine.Random.rotation);
                float ech = UnityEngine.Random.Range(0.65f, 1.55f);
                go.transform.localScale = Vector3.one * ech;

                go.AddComponent<MeshFilter>().sharedMesh = variantes[i % variantes.Length];
                var r = go.AddComponent<MeshRenderer>();
                r.sharedMaterial = matBati;
                r.shadowCastingMode = ShadowCastingMode.Off;

                var bc = go.AddComponent<BoxCollider>();
                bc.size = allonge ? new Vector3(0.45f, 0.12f, 0.14f) : new Vector3(0.22f, 0.20f, 0.22f);
                bc.sharedMaterial = MatierePhysique.MaterielPhysique(prop);

                var rb = go.AddComponent<Rigidbody>();
                rb.mass = allonge ? 1.8f : 4.5f;
                rb.linearVelocity = dir * UnityEngine.Random.Range(4.5f, 14f);
                rb.angularVelocity = UnityEngine.Random.insideUnitSphere * 14f;

                GestionnaireDebris.Instance?.InscrireEclat(go);
            }
        }

        // Pose un impact de balle ou un cratère noirci persistant orienté contre la surface touchée.
        public void PoserMarqueImpact(Vector3 pos, Vector3 normale, float rayon, Transform attache, Color teinteMatiere)
        {
            if (matImpact == null || quadUnite == null) return;
            var go = new GameObject("MarqueImpact");
            if (attache != null) go.transform.SetParent(attache, true);
            else go.transform.SetParent(transform, false);

            Vector3 n = normale.sqrMagnitude > 1e-4f ? normale.normalized : Vector3.up;
            go.transform.position = pos + n * 0.025f;
            go.transform.rotation = Quaternion.LookRotation(-n) * Quaternion.Euler(0, 0, UnityEngine.Random.Range(0f, 360f));
            go.transform.localScale = new Vector3(rayon * 2f, rayon * 2f, 1f);

            go.AddComponent<MeshFilter>().sharedMesh = quadUnite;
            var mr = go.AddComponent<MeshRenderer>();
            mr.sharedMaterial = matImpact;
            mr.shadowCastingMode = ShadowCastingMode.Off;
            mr.receiveShadows = false;

            var bloc = new MaterialPropertyBlock();
            bloc.SetColor(PROP_COULEUR, new Color(teinteMatiere.r, teinteMatiere.g, teinteMatiere.b, 0.94f));
            mr.SetPropertyBlock(bloc);

            GestionnaireDebris.Instance?.InscrireMarque(go);
        }

        public void JouerSonChoc(Vector3 pos, FamilleMatiere famille, float intensite)
        {
            var clip = famille == FamilleMatiere.Bois ? sonBois : sonPierre;
            JouerAudio3D(clip, pos, Mathf.Clamp(intensite * 0.55f, 0.12f, 0.65f), UnityEngine.Random.Range(0.78f, 1.18f));
        }

        void CreerFlash(Vector3 pos, float intensite, float portee, float duree)
        {
            var go = new GameObject("FlashExplosion");
            go.transform.SetParent(transform, false);
            go.transform.position = pos;
            var l = go.AddComponent<Light>();
            l.type = LightType.Point;
            l.color = new Color(1f, 0.62f, 0.22f);
            l.intensity = intensite;
            l.range = portee;
            l.shadows = LightShadows.None;
            l.renderMode = LightRenderMode.ForcePixel;
            flashs.Add((l, intensite, 0f, duree));
        }

        void CreerOndeDeChoc(Vector3 pos, Vector3 normale, float rMin, float rMax, float duree, Color couleur)
        {
            if (matOnde == null || quadUnite == null) return;
            var go = new GameObject("OndeChoc");
            go.transform.SetParent(transform, false);
            Vector3 n = normale.sqrMagnitude > 1e-4f ? normale.normalized : Vector3.up;
            go.transform.position = pos;
            go.transform.rotation = Quaternion.LookRotation(n);
            go.transform.localScale = Vector3.one * (rMin * 2f);

            go.AddComponent<MeshFilter>().sharedMesh = quadUnite;
            var mr = go.AddComponent<MeshRenderer>();
            mr.sharedMaterial = matOnde;
            mr.shadowCastingMode = ShadowCastingMode.Off;
            mr.receiveShadows = false;
            var bloc = new MaterialPropertyBlock();
            bloc.SetColor(PROP_COULEUR, couleur);
            mr.SetPropertyBlock(bloc);
            ondes.Add((go.transform, mr, bloc, rMin, rMax, 0f, duree, couleur));
        }

        void CreerParticulesFeu(Vector3 pos, float echelle, int nombre)
        {
            if (matFeu == null) return;
            var go = new GameObject("BouleDeFeu");
            go.transform.SetParent(transform, false);
            go.transform.position = pos;
            var ps = go.AddComponent<ParticleSystem>();
            var main = ps.main;
            main.duration = 0.25f;
            main.loop = false;
            main.startLifetime = new ParticleSystem.MinMaxCurve(0.26f * echelle + 0.14f, 0.58f * echelle + 0.22f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(1.8f * echelle, 8.5f * echelle);
            main.startSize = new ParticleSystem.MinMaxCurve(1.1f * echelle, 2.9f * echelle);
            main.startRotation = new ParticleSystem.MinMaxCurve(0f, 6.283f);
            main.startColor = new Color(3.8f, 1.75f, 0.42f, 1f); // HDR pour déclencher le bloom URP
            main.gravityModifier = -0.35f;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.stopAction = ParticleSystemStopAction.Destroy;

            var em = ps.emission;
            em.rateOverTime = 0;
            em.SetBursts(new[] { new ParticleSystem.Burst(0f, (short)nombre) });

            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Sphere;
            shape.radius = 0.35f * echelle;

            var sizeLife = ps.sizeOverLifetime;
            sizeLife.enabled = true;
            sizeLife.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(new Keyframe(0f, 0.35f), new Keyframe(0.28f, 1.25f), new Keyframe(1f, 1.85f)));

            var colLife = ps.colorOverLifetime;
            colLife.enabled = true;
            var grad = new Gradient();
            grad.SetKeys(
                new[]
                {
                    new GradientColorKey(new Color(1f, 0.92f, 0.65f), 0f),
                    new GradientColorKey(new Color(1f, 0.42f, 0.08f), 0.38f),
                    new GradientColorKey(new Color(0.35f, 0.06f, 0.02f), 1f),
                },
                new[] { new GradientAlphaKey(1f, 0f), new GradientAlphaKey(0.85f, 0.45f), new GradientAlphaKey(0f, 1f) });
            colLife.color = grad;

            var drag = ps.limitVelocityOverLifetime;
            drag.enabled = true;
            drag.dampen = 0.22f;
            drag.limit = 1.8f;

            var pr = go.GetComponent<ParticleSystemRenderer>();
            pr.sharedMaterial = matFeu;
            ps.Play();
        }

        void CreerNuageFumee(Vector3 pos, Vector3 normale, float echelle, Color poussiere, bool noire)
        {
            if (matFumee == null) return;
            var go = new GameObject("NuageExplosion");
            go.transform.SetParent(transform, false);
            go.transform.position = pos;
            var ps = go.AddComponent<ParticleSystem>();
            var main = ps.main;
            main.duration = 0.35f;
            main.loop = false;
            main.startLifetime = new ParticleSystem.MinMaxCurve(2.8f + echelle * 1.4f, 5.2f + echelle * 2.2f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(2.2f * echelle, 9.5f * echelle);
            main.startSize = new ParticleSystem.MinMaxCurve(1.4f * echelle, 3.6f * echelle);
            main.startRotation = new ParticleSystem.MinMaxCurve(0f, 6.283f);
            Color baseCol = noire ? Color.Lerp(new Color(0.18f, 0.16f, 0.14f, 0.68f), poussiere * 0.62f, 0.42f) : new Color(poussiere.r, poussiere.g, poussiere.b, 0.62f);
            main.startColor = baseCol;
            main.gravityModifier = -0.16f; // panache chaud qui s'élève
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.stopAction = ParticleSystemStopAction.Destroy;

            var em = ps.emission;
            em.rateOverTime = 0;
            em.SetBursts(new[] { new ParticleSystem.Burst(0.03f, (short)(noire ? 20 : 14)) });

            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Hemisphere;
            shape.radius = 0.7f * echelle;
            go.transform.rotation = Quaternion.FromToRotation(Vector3.forward, normale.sqrMagnitude > 1e-4f ? normale : Vector3.up);

            var vel = ps.velocityOverLifetime;
            vel.enabled = true;
            vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(0.8f * Ambiance.VENT_X);
            vel.y = new ParticleSystem.MinMaxCurve(1.1f * echelle, 2.4f * echelle);
            vel.z = new ParticleSystem.MinMaxCurve(0.8f * Ambiance.VENT_Z);

            var sizeLife = ps.sizeOverLifetime;
            sizeLife.enabled = true;
            sizeLife.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(new Keyframe(0f, 0.48f), new Keyframe(0.3f, 1.35f), new Keyframe(1f, 2.9f)));

            var colLife = ps.colorOverLifetime;
            colLife.enabled = true;
            var grad = new Gradient();
            grad.SetKeys(
                new[] { new GradientColorKey(baseCol * 0.85f, 0f), new GradientColorKey(Color.Lerp(baseCol, new Color(0.28f, 0.27f, 0.26f), 0.5f), 1f) },
                new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(0.85f, 0.12f), new GradientAlphaKey(0.60f, 0.55f), new GradientAlphaKey(0f, 1f) });
            colLife.color = grad;

            var drag = ps.limitVelocityOverLifetime;
            drag.enabled = true;
            drag.dampen = 0.18f;
            drag.limit = 2.4f;

            var pr = go.GetComponent<ParticleSystemRenderer>();
            pr.sharedMaterial = matFumee;
            ps.Play();
        }

        void CreerEtincelles(Vector3 pos, Vector3 normale, int nombre, float vitesseMax)
        {
            if (matFeu == null) return;
            var go = new GameObject("Etincelles");
            go.transform.SetParent(transform, false);
            go.transform.position = pos;
            var ps = go.AddComponent<ParticleSystem>();
            var main = ps.main;
            main.duration = 0.1f;
            main.loop = false;
            main.startLifetime = new ParticleSystem.MinMaxCurve(0.35f, 1.35f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(vitesseMax * 0.35f, vitesseMax);
            main.startSize = new ParticleSystem.MinMaxCurve(0.08f, 0.22f);
            main.startColor = new Color(6.5f, 3.1f, 0.65f, 1f);
            main.gravityModifier = 1.55f;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.stopAction = ParticleSystemStopAction.Destroy;

            var em = ps.emission;
            em.rateOverTime = 0;
            em.SetBursts(new[] { new ParticleSystem.Burst(0f, (short)nombre) });

            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Hemisphere;
            shape.radius = 0.22f;
            go.transform.rotation = Quaternion.FromToRotation(Vector3.forward, normale.sqrMagnitude > 1e-4f ? normale : Vector3.up);

            var col = ps.collision;
            col.enabled = true;
            col.type = ParticleSystemCollisionType.World;
            col.bounce = 0.45f;
            col.dampen = 0.25f;

            var colLife = ps.colorOverLifetime;
            colLife.enabled = true;
            var grad = new Gradient();
            grad.SetKeys(
                new[] { new GradientColorKey(new Color(1f, 0.92f, 0.55f), 0f), new GradientColorKey(new Color(1f, 0.28f, 0.04f), 1f) },
                new[] { new GradientAlphaKey(1f, 0f), new GradientAlphaKey(0f, 1f) });
            colLife.color = grad;

            var pr = go.GetComponent<ParticleSystemRenderer>();
            pr.sharedMaterial = matFeu;
            pr.renderMode = ParticleSystemRenderMode.Stretch;
            pr.velocityScale = 0.08f;
            pr.lengthScale = 2.4f;
            ps.Play();
        }

        public void AjouterSecousse(Vector3 source, float amplitude)
        {
            var cam = Camera.main;
            if (cam == null) return;
            float d = Vector3.Distance(cam.transform.position, source);
            float att = amplitude / (1f + d * d * 0.0014f);
            secousseIntensite = Mathf.Min(1.6f, secousseIntensite + att);
        }

        void Update()
        {
            float dt = Time.unscaledDeltaTime;

            for (int i = flashs.Count - 1; i >= 0; i--)
            {
                var f = flashs[i];
                f.age += dt;
                if (f.age >= f.duree || f.lumiere == null)
                {
                    if (f.lumiere != null) Destroy(f.lumiere.gameObject);
                    flashs.RemoveAt(i);
                    continue;
                }
                float t = f.age / f.duree;
                f.lumiere.intensity = f.intensiteInit * Mathf.Pow(1f - t, 2.2f) * (0.85f + 0.15f * Mathf.Sin(f.age * 55f));
                flashs[i] = f;
            }

            for (int i = ondes.Count - 1; i >= 0; i--)
            {
                var o = ondes[i];
                o.age += dt;
                if (o.age >= o.duree || o.anneau == null)
                {
                    if (o.anneau != null) Destroy(o.anneau.gameObject);
                    ondes.RemoveAt(i);
                    continue;
                }
                float t = o.age / o.duree;
                float r = Mathf.Lerp(o.rMin, o.rMax, 1f - Mathf.Pow(1f - t, 2.6f));
                o.anneau.localScale = Vector3.one * (r * 2f);
                var c = o.couleur;
                c.a = o.couleur.a * (1f - t) * (1f - t);
                o.bloc.SetColor(PROP_COULEUR, c);
                o.rendu.SetPropertyBlock(o.bloc);
                ondes[i] = o;
            }

            if (secousseIntensite > 0.002f)
            {
                secoussePhase += dt * 36f;
                float s = secousseIntensite * secousseIntensite;
                DecallageCameraSecousse = new Vector3(
                    (Mathf.PerlinNoise(secoussePhase, 1.3f) - 0.5f) * 0.75f * s,
                    (Mathf.PerlinNoise(2.7f, secoussePhase) - 0.5f) * 0.75f * s,
                    0f);
                RotationCameraSecousse = new Vector3(
                    (Mathf.PerlinNoise(secoussePhase * 1.1f, 7.1f) - 0.5f) * 2.4f * s,
                    (Mathf.PerlinNoise(4.9f, secoussePhase * 1.1f) - 0.5f) * 2.4f * s,
                    (Mathf.PerlinNoise(secoussePhase, 11.4f) - 0.5f) * 3.0f * s);
                secousseIntensite = Mathf.Max(0f, secousseIntensite - dt * 2.1f);
            }
            else
            {
                DecallageCameraSecousse = Vector3.zero;
                RotationCameraSecousse = Vector3.zero;
            }
        }

        void JouerAudio3D(AudioClip clip, Vector3 pos, float volume, float pitch)
        {
            if (clip == null) return;
            var go = new GameObject("SonDestruction");
            go.transform.position = pos;
            var src = go.AddComponent<AudioSource>();
            src.clip = clip;
            src.volume = volume;
            src.pitch = pitch;
            src.spatialBlend = 0.75f;
            src.minDistance = 12f;
            src.maxDistance = 180f;
            src.Play();
            Destroy(go, clip.length / Mathf.Max(0.25f, pitch) + 0.1f);
        }

        // Synthétise une détonation basse fréquence + grondement de souffle.
        AudioClip SynthetiserBoom(float duree, float freqBase, float grondement, uint graine)
        {
            const int HZ = 22050;
            int n = Mathf.Max(128, (int)(duree * HZ));
            var data = new float[n];
            var r = new Unity.Mathematics.Random(graine);
            float lp = 0f, phase = 0f;
            for (int i = 0; i < n; i++)
            {
                float t = (float)i / HZ;
                float env = Mathf.Exp(-t * (4.2f / duree));
                float f = Mathf.Lerp(freqBase * 2.1f, freqBase * 0.45f, Mathf.Clamp01(t * 3.5f));
                phase += f * 2f * Mathf.PI / HZ;
                float bruit = r.NextFloat(-1f, 1f);
                lp = Mathf.Lerp(lp, bruit, 0.08f + 0.25f * Mathf.Exp(-t * 9f));
                float sub = Mathf.Sin(phase) * Mathf.Exp(-t * 6.5f);
                data[i] = Mathf.Clamp((sub * 0.75f + lp * (0.85f + grondement)) * env, -1f, 1f);
            }
            var clip = AudioClip.Create("Boom_" + graine, n, 1, HZ, false);
            clip.SetData(data, 0);
            aDetruire.Add(clip);
            return clip;
        }

        AudioClip SynthetiserClaquement(float duree, float freq, uint graine)
        {
            const int HZ = 22050;
            int n = Mathf.Max(64, (int)(duree * HZ));
            var data = new float[n];
            var r = new Unity.Mathematics.Random(graine);
            float lp = 0f;
            for (int i = 0; i < n; i++)
            {
                float t = (float)i / HZ;
                float env = Mathf.Exp(-t * 28f);
                float bruit = r.NextFloat(-1f, 1f);
                lp = Mathf.Lerp(lp, bruit, 0.45f);
                float siffle = Mathf.Sin(t * freq * 2f * Mathf.PI) * Mathf.Exp(-t * 45f) * 0.35f;
                data[i] = Mathf.Clamp((lp * 0.9f + siffle) * env, -1f, 1f);
            }
            var clip = AudioClip.Create("Clac_" + graine, n, 1, HZ, false);
            clip.SetData(data, 0);
            aDetruire.Add(clip);
            return clip;
        }

        AudioClip SynthetiserBruitChoc(float duree, float freq, uint graine)
        {
            const int HZ = 22050;
            int n = Mathf.Max(64, (int)(duree * HZ));
            var data = new float[n];
            var r = new Unity.Mathematics.Random(graine);
            float lp = 0f;
            for (int i = 0; i < n; i++)
            {
                float t = (float)i / HZ;
                float env = Mathf.Exp(-t * (7f / duree));
                float bruit = r.NextFloat(-1f, 1f);
                lp = Mathf.Lerp(lp, bruit, Mathf.Clamp01(freq / 2200f));
                float crac = Mathf.Sin(t * freq * 2f * Mathf.PI) * Mathf.Exp(-t * 22f) * 0.4f;
                data[i] = Mathf.Clamp((lp * 0.85f + crac) * env, -1f, 1f);
            }
            var clip = AudioClip.Create("Choc_" + graine, n, 1, HZ, false);
            clip.SetData(data, 0);
            aDetruire.Add(clip);
            return clip;
        }

        void OnDestroy()
        {
            if (Instance == this) Instance = null;
            for (int i = 0; i < flashs.Count; i++) if (flashs[i].lumiere != null) Destroy(flashs[i].lumiere.gameObject);
            for (int i = 0; i < ondes.Count; i++) if (ondes[i].anneau != null) Destroy(ondes[i].anneau.gameObject);
            for (int i = 0; i < aDetruire.Count; i++) if (aDetruire[i] != null) Destroy(aDetruire[i]);
            aDetruire.Clear();
        }
    }
}
