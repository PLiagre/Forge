using System;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne.Destruction
{
    // Un morceau réel de bâtiment détaché dans la physique PhysX : masse calculée d'après son volume et sa matière,
    // refroidissement des braises dans le shader `Bati`, poussière au choc, transmission d'écrasement aux structures
    // voisines et sous-fracture secondaire lors d'une chute violente.
    public sealed class DebrisPhysique : MonoBehaviour
    {
        static readonly int MONTEE = Shader.PropertyToID("_Montee");
        static readonly int FEU = Shader.PropertyToID("_Feu");

        public ProprietesMatiere matiere;
        public byte coucheInterieure;
        public Color32 teinteInterieure;
        public Material materiauBati;
        public int niveauFracture;
        public float masse;

        MaillageEditable donnees;
        Rigidbody corps;
        MeshRenderer rendu;
        MaterialPropertyBlock bloc;
        float age;
        float tempsRepos;
        float noircissement;
        float braise;
        float dernierChoc;
        bool dejaFracture;

        public bool EstStabiliseAuSol => age > 2.6f && tempsRepos > 1.6f && aToucheLeSol;
        bool aToucheLeSol;

        public void Initialiser(
            MaillageEditable maillage,
            Mesh meshUnity,
            ProprietesMatiere proprietes,
            byte coucheIn,
            Color32 teinteIn,
            Material materiau,
            float masseCalculee,
            int niveau,
            float suie,
            float chaleur,
            Vector3 vitesseInit,
            Vector3 rotationInit)
        {
            donnees = maillage;
            matiere = proprietes;
            coucheInterieure = coucheIn;
            teinteInterieure = teinteIn;
            materiauBati = materiau;
            masse = Mathf.Clamp(masseCalculee, 6f, 2400f);
            niveauFracture = niveau;
            noircissement = Mathf.Clamp01(suie);
            braise = Mathf.Clamp01(chaleur);

            var filtre = gameObject.AddComponent<MeshFilter>();
            filtre.sharedMesh = meshUnity;
            rendu = gameObject.AddComponent<MeshRenderer>();
            rendu.sharedMaterial = materiau;
            rendu.lightProbeUsage = UnityEngine.Rendering.LightProbeUsage.Off;

            // Collider convexe si le maillage est suffisamment volumétrique, sinon boîte ajustée sans erreur PhysX.
            bool convexeAjoute = false;
            var b = meshUnity.bounds;
            if (meshUnity.vertexCount >= 8 && b.size.x > 0.08f && b.size.y > 0.08f && b.size.z > 0.08f)
            {
                try
                {
                    var mc = gameObject.AddComponent<MeshCollider>();
                    mc.sharedMesh = meshUnity;
                    mc.convex = true;
                    mc.sharedMaterial = MatierePhysique.MaterielPhysique(matiere);
                    convexeAjoute = true;
                }
                catch (Exception)
                {
                    convexeAjoute = false;
                }
            }
            if (!convexeAjoute)
            {
                var bc = gameObject.AddComponent<BoxCollider>();
                bc.center = b.center;
                bc.size = Vector3.Max(b.size, new Vector3(0.14f, 0.14f, 0.14f));
                bc.sharedMaterial = MatierePhysique.MaterielPhysique(matiere);
            }

            corps = gameObject.AddComponent<Rigidbody>();
            corps.mass = masse;
            corps.linearDamping = matiere.famille == FamilleMatiere.Toit ? 0.18f : 0.06f;
            corps.angularDamping = 0.14f;
            corps.maxDepenetrationVelocity = 3.2f;
            corps.interpolation = RigidbodyInterpolation.Interpolate;
            corps.collisionDetectionMode = CollisionDetectionMode.Discrete;
            corps.linearVelocity = vitesseInit;
            corps.angularVelocity = rotationInit;

            bloc = new MaterialPropertyBlock();
            AppliquerNoircissement();
            GestionnaireDebris.Instance?.InscrireDebris(this);
        }

        void AppliquerNoircissement()
        {
            if (rendu == null || bloc == null) return;
            bloc.SetVector(MONTEE, new Vector4(100000f, 100000f, 100000f, 0f));
            bloc.SetVector(FEU, new Vector4(0f, noircissement, braise, 0f));
            rendu.SetPropertyBlock(bloc);
        }

        void Update()
        {
            float dt = Time.deltaTime;
            age += dt;
            if (braise > 0.005f)
            {
                braise = Mathf.Max(0f, braise - dt * 0.11f);
                AppliquerNoircissement();
            }
            if (corps != null)
            {
                if (corps.IsSleeping() || (corps.linearVelocity.sqrMagnitude < 0.04f && corps.angularVelocity.sqrMagnitude < 0.06f))
                    tempsRepos += dt;
                else
                    tempsRepos = 0f;
            }
            if (transform.position.y < -80f) Destroy(gameObject);
        }

        void OnDestroy()
        {
            GestionnaireDebris.Instance?.RetirerDebris(this);
        }

        void OnCollisionEnter(Collision collision)
        {
            if (collision.contactCount > 0 && collision.GetContact(0).normal.y > 0.45f)
                aToucheLeSol = true;
            if (age < 0.22f || dejaFracture) return;
            float vitesse = collision.relativeVelocity.magnitude;
            if (vitesse < 2.8f) return;

            var contact = collision.contactCount > 0 ? collision.GetContact(0) : default;
            Vector3 pt = collision.contactCount > 0 ? contact.point : transform.position;
            Vector3 norm = collision.contactCount > 0 ? contact.normal : Vector3.up;

            // Un gros bloc en chute libre écrase ce qu'il percute : bâtiment voisin, baril de poudre, accessoire.
            float energie = 0.5f * masse * vitesse * vitesse;
            if (energie > 1600f && collision.collider != null)
            {
                var cibleStruct = collision.collider.GetComponentInParent<StructureDestructible>();
                if (cibleStruct != null)
                {
                    cibleStruct.SubirEcrasement(pt, collision.relativeVelocity, masse);
                }
                var baril = collision.collider.GetComponentInParent<BarilDePoudre>();
                if (baril != null && energie > 2400f)
                {
                    baril.Declencher(0.05f);
                }
            }

            if (Time.time - dernierChoc > 0.22f && vitesse > 3.5f)
            {
                dernierChoc = Time.time;
                float intensite = Mathf.Clamp01((vitesse - 3f) / 14f) * Mathf.Clamp01(masse / 350f + 0.35f);
                EffetsDestruction.Instance?.EmettrePoussiereChoc(pt, norm, matiere.couleurPoussiere, intensite);
                if (intensite > 0.22f)
                    EffetsDestruction.Instance?.JouerSonChoc(pt, matiere.famille, intensite);
            }

            // Fracture secondaire réaliste : un gros bloc qui s'écrase à grande vitesse éclate en 2 à 3 morceaux.
            if (vitesse >= matiere.seuilCasseChute
                && niveauFracture < 1
                && masse >= 95f
                && donnees != null
                && !donnees.EstVide
                && GestionnaireDebris.Instance != null
                && GestionnaireDebris.Instance.PeutSousFracturer())
            {
                dejaFracture = true;
                GestionnaireDebris.Instance.TotalCollisionsSecondaires++;
                FracturerSurImpact(pt, norm, corps != null ? corps.linearVelocity : Vector3.zero);
            }
        }

        void FracturerSurImpact(Vector3 pointMonde, Vector3 normaleMonde, Vector3 vitesseCourante)
        {
            Vector3 impactLocal = transform.InverseTransformPoint(pointMonde);
            int cible = masse > 320f ? 3 : 2;
            uint graine = (uint)(Mathf.Abs(pointMonde.x * 73856093f + pointMonde.y * 19349663f + pointMonde.z * 83492791f) + 7);
            var morceaux = DecoupeMaillage.SubFracturer(
                donnees, impactLocal, cible, coucheInterieure, teinteInterieure, matiere.epaisseurTranche, graine);
            if (morceaux.Count <= 1) return;

            var parent = transform.parent;
            var rot = transform.rotation;
            var pos = transform.position;
            var ech = transform.localScale;
            var r = new Unity.Mathematics.Random(math.max(1u, graine));

            EffetsDestruction.Instance?.EmettrePoussiereChoc(pointMonde, normaleMonde, matiere.couleurPoussiere, 0.9f);
            EffetsDestruction.Instance?.JouerSonChoc(pointMonde, matiere.famille, 0.85f);

            for (int i = 0; i < morceaux.Count; i++)
            {
                var m = morceaux[i];
                if (m.EstVide || m.NombreTriangles < 4) continue;
                DecoupeMaillage.SolidifierMorceau(m, matiere.epaisseurTranche * 0.7f, coucheInterieure, teinteInterieure);
                float3 centroide = m.CalculerCentroide(out _);
                m.Translater(-centroide);
                var mesh = m.VersMesh(name + "_s" + i);
                GestionnaireDebris.Instance?.SuivreMaillage(mesh);

                Vector3 posMorceau = pos + rot * Vector3.Scale((Vector3)centroide, ech);
                Vector3 dirEcart = (posMorceau - pointMonde);
                if (dirEcart.sqrMagnitude < 1e-4f) dirEcart = new Vector3(r.NextFloat(-1, 1), 0.4f, r.NextFloat(-1, 1));
                dirEcart.Normalize();

                var go = new GameObject(name + "_eclat_" + i);
                go.transform.SetParent(parent, false);
                go.transform.SetPositionAndRotation(posMorceau + dirEcart * 0.03f, rot);
                go.transform.localScale = ech;

                float mPiece = Mathf.Max(8f, masse / morceaux.Count * r.NextFloat(0.8f, 1.15f));
                Vector3 vInit = vitesseCourante * 0.52f + normaleMonde * r.NextFloat(1.2f, 3.2f) + dirEcart * r.NextFloat(1.4f, 3.6f);
                Vector3 wInit = new Vector3(r.NextFloat(-5f, 5f), r.NextFloat(-5f, 5f), r.NextFloat(-5f, 5f));

                var d = go.AddComponent<DebrisPhysique>();
                d.Initialiser(null, mesh, matiere, coucheInterieure, teinteInterieure, materiauBati,
                    mPiece, niveauFracture + 1, noircissement, braise * 0.8f, vInit, wInit);
            }

            Destroy(gameObject);
        }
    }
}
