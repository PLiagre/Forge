using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne.Destruction
{
    // Scène complète de test de destruction physique : un bourg médiéval fortifié entier (maisons de tous niveaux,
    // courtines crénelées et hourdées, tours rondes, porte fortifiée, chapelle, halle, grenier, four, donjon,
    // clôtures, accessoires et barils de poudre) face à une batterie de siège (canons, mortier, catapultes, couleuvrines).
    // `-forgeDestruction` ouvre la démo interactive ; `-forgeDemoDestruction <dossier>` joue la chorégraphie complète
    // et capture les images de preuve en haute résolution.
    [RequireComponent(typeof(VilleDeMontagne))]
    public sealed class TerrainDeSiege : MonoBehaviour
    {
        public const string SCENE = "Forge_Montagne_Destruction";
        public const string ARGUMENT = "-forgeDestruction";
        public const string ARGUMENT_DEMO = "-forgeDemoDestruction";

        const float COTE_SOL = 512f;
        static readonly Vector2 COIN_SOL = new Vector2(-256f, -220f);
        const int GRILLE_SOL = 512;
        const int MASQUES_SOL = 1024;

        public Shader shaderEffet;

        VilleDeMontagne ville;
        GestionnaireDebris gestionnaire;
        EffetsDestruction effets;
        ArsenalSiege arsenal;
        Transform racineStructures, racineDebris, racineAccessoires;
        GameObject colliderTerrain;
        Mesh meshTerrainPhysique;
        Material materiauDestructible;
        Material materiauVisee;

        // Caméra libre dédiée au siège (avec prise en charge de la secousse d'explosion).
        Vector3 camCible = new Vector3(0f, 3.5f, 22f);
        float camCap = 12f, camInclinaison = 22f, camDistance = 56f;
        Vector3 camCibleVoulue;
        float camCapVoulu, camInclinaisonVoulue, camDistanceVoulue;
        bool cameraAutomatique;
        Vector3 camAutoPos, camAutoVers;

        // Visée & armes.
        TypeArmeSiege armeActive = TypeArmeSiege.Canon;
        LineRenderer ligneTrajectoire;
        LineRenderer cercleImpact;
        Vector3 pointVise;
        bool pointViseValide;
        float prochainTirAuto;

        // État de la démo et du HUD.
        bool bati;
        bool afficherHud = true;
        bool ralenti;
        bool enHiver;
        bool demoAutoEnCours;
        Coroutine coroutineDemo;
        float fpsLisse = 60f;
        int iterAvant, velIterAvant;
        float seuilRebondAvant;
        readonly List<UnityEngine.Object> aDetruire = new List<UnityEngine.Object>();

        // Styles GUI construits une seule fois.
        GUIStyle stylePanneau, styleTitre, styleTexte, styleBouton, styleBoutonActif, styleBadge;
        Texture2D texFond, texFondActif, texBord, texAlerte;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void AuLancement()
        {
            var args = Environment.GetCommandLineArgs();
            bool ouvrir = Array.IndexOf(args, ARGUMENT) >= 0 || Array.IndexOf(args, ARGUMENT_DEMO) >= 0;
            if (ouvrir && SceneManager.GetActiveScene().name != SCENE)
                SceneManager.LoadScene(SCENE);
        }

        // Relief en amphithéâtre doux : batterie de siège sur la crête sud, esplanade devant les remparts,
        // bourg en pente légère, butte du donjon au nord et collines boisées alentour.
        public static float Terrain(float x, float z)
        {
            float creteSud = 2.6f * math.smoothstep(-10f, -26f, z);
            float butteNord = 4.2f * math.smoothstep(44f, 56f, z) * math.smoothstep(34f, 16f, math.abs(x));
            float penteDouce = 0.022f * math.clamp(z, -10f, 50f);
            float loin = math.max(math.abs(x) - 46f, math.max(z - 76f, -z - 42f));
            float collines = 28f * math.smoothstep(0f, 130f, loin)
                + 1.6f * math.sin(x * 0.032f + 0.7f) * math.cos(z * 0.028f) * math.smoothstep(35f, 80f, math.length(new float2(x, z - 20f)));
            return creteSud + butteNord + penteDouce + collines;
        }

        void Awake()
        {
            iterAvant = Physics.defaultSolverIterations;
            velIterAvant = Physics.defaultSolverVelocityIterations;
            seuilRebondAvant = Physics.bounceThreshold;
            Physics.defaultSolverIterations = 8;
            Physics.defaultSolverVelocityIterations = 2;
            Physics.bounceThreshold = 1.5f;

            camCibleVoulue = camCible;
            camCapVoulu = camCap;
            camInclinaisonVoulue = camInclinaison;
            camDistanceVoulue = camDistance;
        }

        void Start()
        {
            ville = GetComponent<VilleDeMontagne>();
            ville.Preparer();

            if (shaderEffet == null)
                shaderEffet = Shader.Find("Forge/Montagne/EffetDestruction");

            // Désactive le promeneur par défaut de la caméra pour laisser le contrôle à la caméra tactique de siège.
            if (ville.vue != null)
            {
                var p = ville.vue.GetComponent<PromeneurDeMontagne>();
                if (p != null) p.enabled = false;
            }

            // Matériau de bâtiment destructible : le shader `Bati` avec `_CHANTIER` activé pour la suie/braise (`_Feu`) et double face.
            materiauDestructible = new Material(ville.BatiEnChantier) { name = "BatiDestructible" };
            ville.Kit.Matieres.Remplir(materiauDestructible, "_BatiCouches");
            materiauDestructible.SetVector("_Montee", new Vector4(100000f, 100000f, 100000f, 0f));
            materiauDestructible.SetVector("_Feu", Vector4.zero);
            aDetruire.Add(materiauDestructible);

            gestionnaire = gameObject.AddComponent<GestionnaireDebris>();
            effets = gameObject.AddComponent<EffetsDestruction>();
            effets.Preparer(shaderEffet);
            arsenal = gameObject.AddComponent<ArsenalSiege>();
            arsenal.Preparer(ville.Kit, materiauDestructible, shaderEffet);

            PeindreLeSol();
            ConstruireColliderTerrain();
            Boiser();
            arsenal.ConstruireBatterie(ville.Kit, Terrain);
            PreparerIndicateursVisee();
            BatirLeBourg();

            ville.Ambiance.AltitudeDuSol = 0f;
            ville.Ambiance.Appliquer(Saison.Automne);
            bati = true;

            // Vérifie si le mode capture automatisée a été demandé en ligne de commande.
            var args = Environment.GetCommandLineArgs();
            int idxDemo = Array.IndexOf(args, ARGUMENT_DEMO);
            if (idxDemo >= 0 && idxDemo + 1 < args.Length)
            {
                string dossier = args[idxDemo + 1];
                StartCoroutine(RoutineCaptureDemo(dossier));
            }
        }

        // Construit (ou reconstruit intégralement) tout le bourg fortifié destructible.
        public void BatirLeBourg()
        {
            if (racineStructures != null) Destroy(racineStructures.gameObject);
            if (racineDebris != null) Destroy(racineDebris.gameObject);
            if (racineAccessoires != null) Destroy(racineAccessoires.gameObject);
            gestionnaire.Vider();

            racineStructures = new GameObject("StructuresDestructibles").transform;
            racineStructures.SetParent(transform, false);
            racineDebris = new GameObject("DebrisPhysiques").transform;
            racineDebris.SetParent(transform, false);
            racineAccessoires = new GameObject("AccessoiresEtPoudre").transform;
            racineAccessoires.SetParent(transform, false);

            var kit = ville.Kit;

            // ---------- 1. Enceinte fortifiée (remparts, tours, porte) ----------
            // Porte fortifiée au centre.
            EleverOuvrage(Ouvrages.Porte(kit, 101, 3, false, true), new Vector3(-3.75f, Terrain(0f, 10f) + 0.05f, 8.5f), 0f, "Porte fortifiée", "Porte", 2.9f, 101, 38);

            // Courtine crénelée ouest (6 modules = 18 m).
            {
                float x0 = -22.2f, z0 = 10.6f, y0 = Terrain(x0, z0);
                var murO = Ouvrages.Courtine(kit, 6, 102, k => Terrain(x0 + k * 3f + 1.5f, z0) - y0, false);
                EleverOuvrage(murO, new Vector3(x0, y0, z0), 0f, "Muraille ouest", "Muraille", 2.7f, 102, 34);
            }

            // Courtine est hourdée en bois (6 modules = 18 m).
            {
                float x0 = 4.2f, z0 = 10.6f, y0 = Terrain(x0, z0);
                var murE = Ouvrages.Courtine(kit, 6, 103, k => Terrain(x0 + k * 3f + 1.5f, z0) - y0, true);
                EleverOuvrage(murE, new Vector3(x0, y0, z0), 0f, "Muraille hourdée est", "Muraille", 2.7f, 103, 34);
            }

            // Deux tours rondes flanquant l'enceinte.
            EleverOuvrage(Ouvrages.TourRonde(kit, 104, 3, false, true), new Vector3(-24.2f, Terrain(-24.2f, 11.4f), 11.4f), 15f, "Tour ronde ouest", "Tour", 2.8f, 104, 34);
            EleverOuvrage(Ouvrages.TourRonde(kit, 105, 3, false, false), new Vector3(24.2f, Terrain(24.2f, 11.4f), 11.4f), -15f, "Tour ronde est", "Tour", 2.8f, 105, 32);

            // Clôtures avant-poste en bois.
            EleverOuvrage(Ouvrages.Cloture(kit, "pieux", 6, 106, 2, k => Terrain(-14f + k * 1.5f, 3f) - Terrain(-14f, 3f)), new Vector3(-14f, Terrain(-14f, 3f), 3f), 0f, "Palissade ouest", "Clôture", 2.2f, 106, 12);
            EleverOuvrage(Ouvrages.Cloture(kit, "perches", 6, 107, -1, k => Terrain(5f + k * 1.5f, 3f) - Terrain(5f, 3f)), new Vector3(5f, Terrain(5f, 3f), 3f), 0f, "Clôture est", "Clôture", 2.2f, 107, 12);

            // ---------- 2. Maisons médiévales de tous niveaux ----------
            EleverMaison(new FicheDeMaison { graine = 201, niveau = 1, largeur = 6.2f, profondeur = 8.4f, etages = 0, usage = UsageDeMaison.Logis, pignonSurRue = true }, -23.5f, 22.5f, 4f, "Chaumière ouest", 2.6f, 24);
            EleverMaison(new FicheDeMaison { graine = 202, niveau = 2, largeur = 7.4f, profondeur = 9.4f, etages = 1, usage = UsageDeMaison.Echoppe, pignonSurRue = true }, -14.8f, 22.5f, 0f, "Échoppe à colombages", 2.8f, 32);
            EleverMaison(new FicheDeMaison { graine = 203, niveau = 3, largeur = 8.4f, profondeur = 9.2f, etages = 2, usage = UsageDeMaison.Logis, pignonSurRue = false }, 3.8f, 22.5f, 0f, "Maison bourgeoise", 2.9f, 38);
            EleverMaison(new FicheDeMaison { graine = 204, niveau = 2, largeur = 6.6f, profondeur = 9.0f, etages = 1, usage = UsageDeMaison.Echoppe, pignonSurRue = true }, 12.6f, 22.5f, 0f, "Maison mitoyenne", 2.7f, 32);
            EleverMaison(new FicheDeMaison { graine = 205, niveau = 1, largeur = 7.2f, profondeur = 7.8f, etages = 0, usage = UsageDeMaison.Etable, pignonSurRue = false }, 20.5f, 23.5f, -6f, "Grange en torchis", 2.6f, 24);

            // ---------- 3. Grands bâtiments communs ----------
            EleverOuvrage(Ouvrages.Halle(kit, 301, 4), new Vector3(-20f, Terrain(-15.5f, 39f) + 0.12f, 36.5f), 0f, "Halle de marché", "Halle", 3.0f, 301, 32);
            EleverOuvrage(Ouvrages.Grenier(kit, 302), new Vector3(-4.5f, Terrain(-4.5f, 38f) + 0.08f, 38f), 0f, "Grenier communal", "Commun", 2.5f, 302, 22);
            EleverOuvrage(Ouvrages.Four(kit, 303), new Vector3(3.5f, Terrain(3.5f, 38f) + 0.08f, 38f), -12f, "Four à pain", "Commun", 2.2f, 303, 16);
            EleverOuvrage(Ouvrages.Chapelle(kit, 304, 3, true), new Vector3(11.5f, Terrain(15f, 39f) + 0.12f, 35.5f), -6f, "Chapelle", "Chapelle", 3.1f, 304, 42);

            // ---------- 4. Donjon massif sur la hauteur ----------
            EleverOuvrage(Ouvrages.TourCarree(kit, 401, 5, 4, true, true), new Vector3(-3.75f, Terrain(0f, 55f) + 0.1f, 52.5f), 0f, "Donjon carré", "Donjon", 3.1f, 401, 46);
            {
                float x0 = -15f, z0 = 49.5f, y0 = Terrain(x0, z0 + 2f);
                var sout = Ouvrages.Soutenement(kit, 20, 402, k => Terrain(x0 + k * 1.5f + 0.75f, z0 + 2f) - y0, false, false, true);
                EleverOuvrage(sout, new Vector3(x0, y0, z0), 0f, "Mur de terrasse", "Muraille", 3.0f, 402, 22);
            }

            // ---------- 5. Barils de poudre explosifs & accessoires destructibles ----------
            PoserBarilDePoudre(new Vector3(-1.8f, Terrain(-1.8f, 8.2f), 8.2f));
            PoserBarilDePoudre(new Vector3(2.2f, Terrain(2.2f, 8.2f), 8.2f));
            PoserBarilDePoudre(new Vector3(-13.5f, Terrain(-13.5f, 9.5f), 9.5f));
            PoserBarilDePoudre(new Vector3(13.5f, Terrain(13.5f, 9.5f), 9.5f));
            PoserBarilDePoudre(new Vector3(-10.5f, Terrain(-10.5f, 21.3f), 21.3f));
            PoserBarilDePoudre(new Vector3(7.5f, Terrain(7.5f, 21.3f), 21.3f));
            PoserBarilDePoudre(new Vector3(-15f, Terrain(-15f, 35.2f), 35.2f));

            PoserAccessoire("puits", new Vector3(-1.5f, Terrain(-1.5f, 28f), 28f), 15f, 180f, 120f);
            PoserAccessoire("charrette", new Vector3(-5.2f, Terrain(-5.2f, 18.5f), 18.5f), 55f, 90f, 45f);
            PoserAccessoire("charrette", new Vector3(6.8f, Terrain(6.8f, 31.5f), 31.5f), -35f, 90f, 45f);
            foreach (var p in new[] { new Vector2(-11.5f, 21.5f), new Vector2(-12.3f, 21.2f), new Vector2(5.2f, 21.4f), new Vector2(14.5f, 21.5f), new Vector2(-17f, 35.5f), new Vector2(-16.1f, 35.2f) })
                PoserAccessoire("tonneau", new Vector3(p.x, Terrain(p.x, p.y), p.y), p.x * 19f, 28f, 25f);
            foreach (var p in new[] { new Vector2(-9.2f, 21.4f), new Vector2(8.6f, 21.5f), new Vector2(-3.2f, 34.5f), new Vector2(2.4f, 34.2f) })
                PoserAccessoire("caisse_0", new Vector3(p.x, Terrain(p.x, p.y), p.y), p.y * 13f, 22f, 22f);

            // Met à jour la carte d'exposition au ciel pour les ombres ambiantes de Forge.
            ville.RefaireLeCiel(new Vector2(-45f, -30f), 110f, 512);
        }

        void EleverMaison(FicheDeMaison f, float x, float z, float lacet, string nom, float tailleCellule, int maxCellules)
        {
            var q = Quaternion.Euler(0f, lacet, 0f);
            Vector3 P(float lx, float lz) => new Vector3(x, 0f, z) + q * new Vector3(lx, 0f, lz);
            Vector3 c0 = P(0, 0), c1 = P(f.largeur, 0), c2 = P(0, f.profondeur), c3 = P(f.largeur, f.profondeur);
            float seuil = math.max(Terrain(c0.x, c0.z), Terrain(c1.x, c1.z)) + 0.16f;
            f.sol = new float4(Terrain(c0.x, c0.z), Terrain(c1.x, c1.z), Terrain(c2.x, c2.z), Terrain(c3.x, c3.z)) - seuil;
            var m = CompositionDeMaison.Composer(ville.Kit, f);
            EleverOuvrage(m, new Vector3(x, seuil, z), lacet, nom, "Maison", tailleCellule, f.graine, maxCellules, f.sol);
        }

        void EleverOuvrage(MaisonComposee m, Vector3 pos, float lacet, string nom, string categorie, float tailleCellule, uint graine, int maxCellules, float4? solForce = null)
        {
            float4 sol = solForce ?? new float4(-0.6f, -0.6f, -0.6f, -0.6f);
            var go = new GameObject(nom);
            go.transform.SetParent(racineStructures, false);
            go.transform.SetPositionAndRotation(pos, Quaternion.Euler(0f, lacet, 0f));
            var s = go.AddComponent<StructureDestructible>();
            s.Initialiser(ville.Kit, m, sol, ville.Bati, materiauDestructible, racineDebris, nom, categorie, tailleCellule, graine, maxCellules);
        }

        void PoserBarilDePoudre(Vector3 pos)
        {
            var go = new GameObject("BarilDePoudre");
            go.transform.SetParent(racineAccessoires, false);
            go.transform.position = pos;
            var mailles = ville.MaillagesDUnObjet("tonneau", 9);
            go.AddComponent<MeshFilter>().sharedMesh = mailles[0];
            var mr = go.AddComponent<MeshRenderer>();
            mr.sharedMaterial = materiauDestructible;
            var bloc = new MaterialPropertyBlock();
            // Teinte rouge sombre distinctive (poudre noire) via `_Vue` du shader Bati.
            bloc.SetVector("_Montee", new Vector4(100000f, 100000f, 100000f, 0f));
            bloc.SetVector("_Vue", new Vector4(0.55f, 0.08f, 0.05f, 1f));
            mr.SetPropertyBlock(bloc);
            var bc = go.AddComponent<BoxCollider>();
            bc.center = mailles[0].bounds.center;
            bc.size = Vector3.Max(mailles[0].bounds.size, new Vector3(0.6f, 0.9f, 0.6f));
            var rb = go.AddComponent<Rigidbody>();
            rb.mass = 38f;
            rb.Sleep();
            go.AddComponent<BarilDePoudre>();
        }

        void PoserAccessoire(string piece, Vector3 pos, float lacet, float masse, float sante)
        {
            var mailles = ville.MaillagesDUnObjet(piece, (uint)(Mathf.Abs(pos.x * 17f) + 3));
            var go = new GameObject("Prop_" + piece);
            go.transform.SetParent(racineAccessoires, false);
            go.transform.SetPositionAndRotation(pos + Vector3.up * 0.03f, Quaternion.Euler(0f, lacet, 0f));
            go.AddComponent<MeshFilter>().sharedMesh = mailles[0];
            var mr = go.AddComponent<MeshRenderer>();
            mr.sharedMaterial = materiauDestructible;
            var bc = go.AddComponent<BoxCollider>();
            bc.center = mailles[0].bounds.center;
            bc.size = Vector3.Max(mailles[0].bounds.size, new Vector3(0.45f, 0.45f, 0.45f));
            var acc = go.AddComponent<AccessoirePhysique>();
            acc.sante = sante;
            acc.Preparer(masse, materiauDestructible, (byte)ville.Kit.Matieres.Indice("poutre"));
        }

        void PeindreLeSol()
        {
            var h = new float[GRILLE_SOL * GRILLE_SOL];
            var m = new half4[MASQUES_SOL * MASQUES_SOL];
            for (int j = 0; j < GRILLE_SOL; j++)
                for (int i = 0; i < GRILLE_SOL; i++)
                    h[j * GRILLE_SOL + i] = Terrain(COIN_SOL.x + (i + 0.5f) * COTE_SOL / GRILLE_SOL, COIN_SOL.y + (j + 0.5f) * COTE_SOL / GRILLE_SOL);

            for (int j = 0; j < MASQUES_SOL; j++)
                for (int i = 0; i < MASQUES_SOL; i++)
                {
                    float x = COIN_SOL.x + (i + 0.5f) * COTE_SOL / MASQUES_SOL;
                    float z = COIN_SOL.y + (j + 0.5f) * COTE_SOL / MASQUES_SOL;
                    float route = math.smoothstep(4.2f, 1.8f, math.abs(x)) * math.smoothstep(-32f, -24f, z) * math.smoothstep(54f, 44f, z);
                    float rue = math.smoothstep(4.8f, 1.6f, math.abs(z - 19f)) * math.smoothstep(28f, 20f, math.abs(x));
                    float place = math.smoothstep(14f, 8.5f, math.distance(new float2(x, z), new float2(-1f, 30f)));
                    float passage = math.max(route, math.max(rue * 0.9f, place * 0.92f));
                    float pave = math.max(place * 0.85f, math.smoothstep(3.2f, 1.4f, math.abs(x)) * math.smoothstep(6f, 12f, z) * math.smoothstep(44f, 36f, z) * 0.75f);
                    m[j * MASQUES_SOL + i] = new half4(math.half(passage), math.half(pave), math.half(math.saturate(1f - passage)), default);
                }
            ville.Sol.Poser(COIN_SOL, COTE_SOL, h, GRILLE_SOL, m, MASQUES_SOL);
        }

        // Construit un MeshCollider fidèle au millimètre près à `Terrain(x, z)` pour les collisions PhysX des débris et boulets.
        void ConstruireColliderTerrain()
        {
            const float X0 = -90f, X1 = 90f, Z0 = -60f, Z1 = 110f;
            const int NX = 120, NZ = 114;
            var verts = new Vector3[(NX + 1) * (NZ + 1)];
            for (int j = 0; j <= NZ; j++)
                for (int i = 0; i <= NX; i++)
                {
                    float x = Mathf.Lerp(X0, X1, (float)i / NX);
                    float z = Mathf.Lerp(Z0, Z1, (float)j / NZ);
                    verts[j * (NX + 1) + i] = new Vector3(x, Terrain(x, z), z);
                }
            var tris = new int[NX * NZ * 6];
            int q = 0;
            for (int j = 0; j < NZ; j++)
                for (int i = 0; i < NX; i++)
                {
                    int a = j * (NX + 1) + i, b = a + 1, c = a + NX + 1, d = c + 1;
                    tris[q++] = a; tris[q++] = c; tris[q++] = d;
                    tris[q++] = a; tris[q++] = d; tris[q++] = b;
                }
            meshTerrainPhysique = new Mesh { name = "TerrainPhysiqueSiege", indexFormat = IndexFormat.UInt32 };
            meshTerrainPhysique.vertices = verts;
            meshTerrainPhysique.triangles = tris;
            meshTerrainPhysique.RecalculateNormals();
            meshTerrainPhysique.RecalculateBounds();
            aDetruire.Add(meshTerrainPhysique);

            colliderTerrain = new GameObject("SolPhysique");
            colliderTerrain.transform.SetParent(transform, false);
            var mc = colliderTerrain.AddComponent<MeshCollider>();
            mc.sharedMesh = meshTerrainPhysique;
            mc.sharedMaterial = MatierePhysique.MaterielSol();
        }

        void Boiser()
        {
            var arbres = ville.reglages.arbres;
            var plants = new List<Plant>();
            var r = new Random(1400);
            int[] sapins = arbres.Variantes("sapin"), hetres = arbres.Variantes("hetre"), melezes = arbres.Variantes("meleze");
            for (int i = 0; i < 6500; i++)
            {
                float x = r.NextFloat(-220f, 220f), z = r.NextFloat(-160f, 220f);
                if (math.abs(x) < 42f && z > -40f && z < 72f) continue;
                float d = math.max(math.abs(x) - 42f, math.max(z - 72f, -z - 40f));
                if (r.NextFloat() > math.smoothstep(0f, 35f, d) * 0.45f) continue;
                var v = r.NextFloat() < 0.6f ? sapins : r.NextFloat() < 0.6f ? hetres : melezes;
                plants.Add(new Plant { ou = new float3(x, Terrain(x, z) - 0.12f, z), taille = r.NextFloat(0.75f, 1.2f), lacet = r.NextFloat(0f, 6.28f), hasard = r.NextFloat(), essence = v[r.NextInt(v.Length)] });
            }
            ville.Foret.Planter(plants);
        }

        void PreparerIndicateursVisee()
        {
            materiauVisee = new Material(shaderEffet) { name = "ViseeBalistique" };
            materiauVisee.SetFloat("_Mode", 1f);
            materiauVisee.SetFloat("_Douceur", 0.05f);
            materiauVisee.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
            materiauVisee.SetFloat("_DstBlend", (float)BlendMode.One);
            materiauVisee.SetColor("_Couleur", new Color(2.4f, 1.6f, 0.45f, 0.85f));
            aDetruire.Add(materiauVisee);

            var goArc = new GameObject("CourbeBalistique");
            goArc.transform.SetParent(transform, false);
            ligneTrajectoire = goArc.AddComponent<LineRenderer>();
            ligneTrajectoire.sharedMaterial = materiauVisee;
            ligneTrajectoire.startWidth = 0.14f;
            ligneTrajectoire.endWidth = 0.08f;
            ligneTrajectoire.positionCount = 28;
            ligneTrajectoire.shadowCastingMode = ShadowCastingMode.Off;
            ligneTrajectoire.receiveShadows = false;

            var goCercle = new GameObject("CercleImpact");
            goCercle.transform.SetParent(transform, false);
            cercleImpact = goCercle.AddComponent<LineRenderer>();
            cercleImpact.sharedMaterial = materiauVisee;
            cercleImpact.loop = true;
            cercleImpact.startWidth = 0.16f;
            cercleImpact.endWidth = 0.16f;
            cercleImpact.positionCount = 32;
            cercleImpact.shadowCastingMode = ShadowCastingMode.Off;
            cercleImpact.receiveShadows = false;
        }

        void Update()
        {
            if (!bati) return;
            fpsLisse = Mathf.Lerp(fpsLisse, 1f / Mathf.Max(0.001f, Time.unscaledDeltaTime), 0.08f);

            var k = Keyboard.current;
            var m = Mouse.current;

            if (k != null)
            {
                if (k.digit1Key.wasPressedThisFrame) armeActive = TypeArmeSiege.Canon;
                if (k.digit2Key.wasPressedThisFrame) armeActive = TypeArmeSiege.ObusExplosif;
                if (k.digit3Key.wasPressedThisFrame) armeActive = TypeArmeSiege.Catapulte;
                if (k.digit4Key.wasPressedThisFrame) armeActive = TypeArmeSiege.Balles;
                if (k.digit5Key.wasPressedThisFrame) armeActive = TypeArmeSiege.Barrage;
                if (k.spaceKey.wasPressedThisFrame) BasculerRalenti();
                if (k.rKey.wasPressedThisFrame) { ArreterDemoAuto(); BatirLeBourg(); }
                if (k.bKey.wasPressedThisFrame) BasculerDemoAuto();
                if (k.tKey.wasPressedThisFrame) BasculerSaison();
                if (k.hKey.wasPressedThisFrame) afficherHud = !afficherHud;
                if (k.fKey.wasPressedThisFrame) { cameraAutomatique = false; ReinitialiserCamera(); }
                if (k.escapeKey.wasPressedThisFrame && !Application.isEditor) Application.Quit();
            }

            if (!cameraAutomatique)
            {
                MettreAJourCameraLibre(k, m);
                MettreAJourViseeEtTir(m);
            }
            else if (ville.vue != null)
            {
                ligneTrajectoire.enabled = false;
                cercleImpact.enabled = false;
                ville.vue.transform.position = camAutoPos + effets.DecallageCameraSecousse;
                ville.vue.transform.LookAt(camAutoVers);
                ville.vue.transform.rotation *= Quaternion.Euler(effets.RotationCameraSecousse);
            }
        }

        void MettreAJourCameraLibre(Keyboard k, Mouse m)
        {
            if (ville.vue == null) return;
            float dt = Time.unscaledDeltaTime;
            Vector3 depl = Vector3.zero;
            if (k != null)
            {
                if (k.wKey.isPressed || k.zKey.isPressed || k.upArrowKey.isPressed) depl.z += 1f;
                if (k.sKey.isPressed || k.downArrowKey.isPressed) depl.z -= 1f;
                if (k.dKey.isPressed || k.rightArrowKey.isPressed) depl.x += 1f;
                if (k.aKey.isPressed || k.qKey.isPressed || k.leftArrowKey.isPressed) depl.x -= 1f;
                if (k.eKey.isPressed || k.pageUpKey.isPressed) camInclinaisonVoulue = Mathf.Clamp(camInclinaisonVoulue + 32f * dt, 6f, 78f);
                if (k.cKey.isPressed || k.pageDownKey.isPressed) camInclinaisonVoulue = Mathf.Clamp(camInclinaisonVoulue - 32f * dt, 6f, 78f);
            }
            float mult = (k != null && k.leftShiftKey.isPressed) ? 1.85f : 1f;
            if (depl.sqrMagnitude > 0.01f)
            {
                Vector3 avant = Quaternion.Euler(0f, camCapVoulu, 0f) * depl.normalized;
                camCibleVoulue += avant * (camDistanceVoulue * 0.65f * mult * dt);
                camCibleVoulue.x = Mathf.Clamp(camCibleVoulue.x, -75f, 75f);
                camCibleVoulue.z = Mathf.Clamp(camCibleVoulue.z, -45f, 95f);
            }

            if (m != null)
            {
                var d = m.delta.ReadValue();
                if (m.rightButton.isPressed)
                {
                    camCapVoulu += d.x * 0.22f;
                    camInclinaisonVoulue = Mathf.Clamp(camInclinaisonVoulue - d.y * 0.18f, 6f, 78f);
                }
                if (m.middleButton.isPressed)
                {
                    camCibleVoulue += Quaternion.Euler(0f, camCapVoulu, 0f) * new Vector3(-d.x, 0f, -d.y) * (camDistanceVoulue * 0.0014f);
                }
                float molette = m.scroll.ReadValue().y;
                if (Mathf.Abs(molette) > 0.01f)
                {
                    float crans = Mathf.Abs(molette) >= 20f ? molette / 120f : molette;
                    camDistanceVoulue = Mathf.Clamp(camDistanceVoulue * Mathf.Pow(0.86f, crans), 8f, 130f);
                }
            }

            float t = 1f - Mathf.Exp(-10f * dt);
            camCible = Vector3.Lerp(camCible, camCibleVoulue, t);
            camCap = Mathf.LerpAngle(camCap, camCapVoulu, t);
            camInclinaison = Mathf.Lerp(camInclinaison, camInclinaisonVoulue, t);
            camDistance = Mathf.Lerp(camDistance, camDistanceVoulue, t);

            float solCible = Terrain(camCible.x, camCible.z);
            Vector3 pivot = new Vector3(camCible.x, solCible + 2.8f, camCible.z);
            Quaternion rot = Quaternion.Euler(camInclinaison, camCap, 0f);
            Vector3 pos = pivot + rot * Vector3.back * camDistance;
            pos.y = Mathf.Max(pos.y, Terrain(pos.x, pos.z) + 1.5f);

            ville.vue.transform.SetPositionAndRotation(pos + effets.DecallageCameraSecousse, rot * Quaternion.Euler(effets.RotationCameraSecousse));
        }

        void MettreAJourViseeEtTir(Mouse m)
        {
            if (m == null || ville.vue == null) return;
            Vector2 posSouris = m.position.ReadValue();
            // Ne pas tirer si la souris survole les boutons du bandeau bas.
            bool surHud = afficherHud && (posSouris.y < 92f || (posSouris.x < 390f && posSouris.y > Screen.height - 220f));

            var rayon = ville.vue.ScreenPointToRay(posSouris);
            RaycastHit hit = default;
            pointViseValide = !surHud && Physics.Raycast(rayon, out hit, 280f, ~0, QueryTriggerInteraction.Ignore);
            if (pointViseValide)
            {
                pointVise = hit.point;
                AfficherVisee(hit.point, hit.normal);

                bool clic = m.leftButton.wasPressedThisFrame;
                bool rafale = armeActive == TypeArmeSiege.Balles && m.leftButton.isPressed && Time.unscaledTime >= prochainTirAuto;
                if (clic || rafale)
                {
                    arsenal.Tirer(armeActive, pointVise);
                    prochainTirAuto = Time.unscaledTime + 0.18f;
                }
            }
            else
            {
                ligneTrajectoire.enabled = false;
                cercleImpact.enabled = false;
            }
        }

        void AfficherVisee(Vector3 cible, Vector3 normale)
        {
            var fiche = ArsenalSiege.Fiche(armeActive);
            Vector3 depart = arsenal.PointDepartPour(armeActive, cible);
            Vector3 v0 = Balistique.VitessePourAtteindre(depart, cible, fiche.vitesseTir, fiche.flecheArc, out float tVol);

            ligneTrajectoire.enabled = true;
            int n = ligneTrajectoire.positionCount;
            for (int i = 0; i < n; i++)
            {
                float t = tVol * i / (n - 1);
                ligneTrajectoire.SetPosition(i, Balistique.PositionALInstant(depart, v0, t));
            }

            cercleImpact.enabled = true;
            float r = armeActive == TypeArmeSiege.Barrage ? 8.5f : armeActive == TypeArmeSiege.Balles ? 1.5f : Mathf.Max(1.2f, fiche.rayonExplosion * 0.72f);
            Vector3 up = normale.sqrMagnitude > 1e-4f ? normale.normalized : Vector3.up;
            Vector3 u = Vector3.Cross(Mathf.Abs(up.y) < 0.9f ? Vector3.up : Vector3.right, up).normalized;
            Vector3 v = Vector3.Cross(up, u);
            int m = cercleImpact.positionCount;
            for (int i = 0; i < m; i++)
            {
                float a = i * Mathf.PI * 2f / m;
                cercleImpact.SetPosition(i, cible + up * 0.14f + (u * Mathf.Cos(a) + v * Mathf.Sin(a)) * r);
            }
        }

        void BasculerRalenti()
        {
            ralenti = !ralenti;
            Time.timeScale = ralenti ? 0.25f : 1f;
            Time.fixedDeltaTime = 0.02f * Time.timeScale;
        }

        void BasculerSaison()
        {
            enHiver = !enHiver;
            ville.Ambiance.Appliquer(enHiver ? Saison.Hiver : Saison.Automne);
        }

        void ReinitialiserCamera()
        {
            camCibleVoulue = new Vector3(0f, 3.5f, 22f);
            camCapVoulu = 12f;
            camInclinaisonVoulue = 22f;
            camDistanceVoulue = 56f;
        }

        void BasculerDemoAuto()
        {
            if (demoAutoEnCours) ArreterDemoAuto();
            else coroutineDemo = StartCoroutine(RoutineDemoInteractive());
        }

        void ArreterDemoAuto()
        {
            if (coroutineDemo != null) { StopCoroutine(coroutineDemo); coroutineDemo = null; }
            demoAutoEnCours = false;
            cameraAutomatique = false;
        }

        // Démo cinématique en boucle jouable en direct avec la touche `B`.
        IEnumerator RoutineDemoInteractive()
        {
            demoAutoEnCours = true;
            cameraAutomatique = true;
            BatirLeBourg();
            yield return new WaitForSeconds(0.8f);

            // 1. Plan large puis salve de balles sur la porte et les façades.
            camAutoPos = new Vector3(-16f, Terrain(-16f, -12f) + 9f, -12f);
            camAutoVers = new Vector3(0f, 6f, 16f);
            yield return new WaitForSeconds(1.2f);
            arsenal.Tirer(TypeArmeSiege.Balles, new Vector3(-11f, Terrain(-11f, 22f) + 4f, 22f), new Vector3(-6f, Terrain(-6f, -2f) + 3f, -2f));
            yield return new WaitForSeconds(0.55f);
            arsenal.Tirer(TypeArmeSiege.Balles, new Vector3(0f, Terrain(0f, 10f) + 4.5f, 10f), new Vector3(4f, Terrain(4f, -4f) + 3f, -4f));
            yield return new WaitForSeconds(1.4f);

            // 2. Canons en brèche sur la courtine ouest.
            camAutoPos = new Vector3(-24f, Terrain(-24f, -8f) + 9.5f, -8f);
            camAutoVers = new Vector3(-12f, 5f, 11f);
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(-13.5f, Terrain(-13.5f, 10.6f) + 3.2f, 10.6f));
            yield return new WaitForSeconds(0.45f);
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(-10.5f, Terrain(-10.5f, 10.6f) + 2.4f, 10.6f));
            yield return new WaitForSeconds(0.45f);
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(-13.5f, Terrain(-13.5f, 9.5f) + 1.0f, 9.5f)); // déclenche le baril!
            yield return new WaitForSeconds(2.6f);

            // 3. Obus explosifs au cœur du village sur les maisons à colombages.
            camAutoPos = new Vector3(24f, Terrain(24f, 2f) + 15f, 2f);
            camAutoVers = new Vector3(2f, 5f, 25f);
            arsenal.Tirer(TypeArmeSiege.ObusExplosif, new Vector3(-11f, Terrain(-11f, 23f) + 3f, 23f));
            yield return new WaitForSeconds(0.55f);
            arsenal.Tirer(TypeArmeSiege.ObusExplosif, new Vector3(7.5f, Terrain(7.5f, 22.5f) + 2.5f, 22.5f));
            yield return new WaitForSeconds(3.2f);

            // 4. Catapultes et sape de la tour ronde + donjon.
            camAutoPos = new Vector3(-30f, Terrain(-30f, 18f) + 16f, 18f);
            camAutoVers = new Vector3(-4f, 9f, 44f);
            arsenal.Tirer(TypeArmeSiege.Catapulte, new Vector3(-16f, Terrain(-16f, 39f) + 5f, 39f));
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(-3.5f, Terrain(-3.5f, 53f) + 2.2f, 53f));
            yield return new WaitForSeconds(0.45f);
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(2.2f, Terrain(2.2f, 53f) + 2.2f, 53f));
            arsenal.Tirer(TypeArmeSiege.ObusExplosif, new Vector3(0f, Terrain(0f, 53f) + 2.5f, 53f));
            yield return new WaitForSeconds(3.6f);

            // 5. Barrage général sur la chapelle et la porte.
            camAutoPos = new Vector3(28f, Terrain(28f, -14f) + 19f, -14f);
            camAutoVers = new Vector3(2f, 6f, 24f);
            arsenal.Tirer(TypeArmeSiege.Barrage, new Vector3(13f, Terrain(13f, 35f) + 3f, 35f));
            arsenal.Tirer(TypeArmeSiege.Barrage, new Vector3(0f, Terrain(0f, 11f) + 3f, 11f));
            yield return new WaitForSeconds(4.5f);

            demoAutoEnCours = false;
            cameraAutomatique = false;
        }

        // Chorégraphie de preuve headless : joue tous les types d'armes et capture 7 clichés 1920x1080 + rapport.txt.
        IEnumerator RoutineCaptureDemo(string dossier)
        {
            Directory.CreateDirectory(dossier);
            Application.runInBackground = true;
            cameraAutomatique = true;
            afficherHud = false;
            yield return null;
            yield return null;

            // 01 : Village fortifié intact (vue panoramique).
            PoserCameraCapture(new Vector3(-34f, Terrain(-34f, -18f) + 21f, -18f), new Vector3(2f, 6f, 26f), 50f);
            yield return AttendreImages(10);
            yield return CapturerImage(Path.Combine(dossier, "01_village_intact.png"));

            // 02 : Salves de balles sur la maison à colombages et la porte (gros plan sur les impacts + éclats).
            PoserCameraCapture(new Vector3(-7.5f, Terrain(-7.5f, 12.5f) + 5.2f, 12.5f), new Vector3(-11.5f, 5.2f, 22.8f), 46f);
            yield return AttendreImages(4);
            for (int s = 0; s < 3; s++)
            {
                arsenal.Tirer(TypeArmeSiege.Balles, new Vector3(-11.4f + s * 0.7f, Terrain(-11f, 22.5f) + 3.6f, 22.5f), new Vector3(-7f, Terrain(-7f, 14f) + 3.2f, 14f));
                yield return new WaitForSeconds(0.14f);
            }
            yield return new WaitForSeconds(0.22f);
            yield return CapturerImage(Path.Combine(dossier, "02_impacts_balles.png"));

            // 03 : Tir de canon sur la muraille ouest + baril de poudre (capture en pleine explosion et brèche!).
            PoserCameraCapture(new Vector3(-26f, Terrain(-26f, -5f) + 10.5f, -5f), new Vector3(-12f, 4.8f, 11f), 48f);
            yield return AttendreImages(3);
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(-14.2f, Terrain(-14.2f, 10.6f) + 3.4f, 10.6f));
            yield return new WaitForSeconds(0.22f);
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(-12.8f, Terrain(-12.8f, 10.6f) + 2.4f, 10.6f));
            yield return new WaitForSeconds(0.42f);
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(-13.5f, Terrain(-13.5f, 9.5f) + 0.6f, 9.5f));
            yield return new WaitForSeconds(0.55f);
            yield return CapturerImage(Path.Combine(dossier, "03_canon_breche_explosion.png"));

            // 04 : Obus explosifs au cœur des maisons + réaction en chaîne (cadrage direct dans la rue principale).
            PoserCameraCapture(new Vector3(-16f, Terrain(-16f, 15f) + 11.5f, 15f), new Vector3(4f, 5.5f, 25f), 50f);
            yield return AttendreImages(3);
            arsenal.Tirer(TypeArmeSiege.ObusExplosif, new Vector3(7.5f, Terrain(7.5f, 22.5f) + 2.8f, 22.5f));
            arsenal.Tirer(TypeArmeSiege.ObusExplosif, new Vector3(13.5f, Terrain(13.5f, 23f) + 3.0f, 23f));
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(6.5f, Terrain(6.5f, 22.5f) + 4.0f, 22.5f));
            // Attendre exactement l'impact des mortiers (~3.55 s de vol) pour photographier la boule de feu!
            yield return new WaitForSeconds(3.55f);
            yield return CapturerImage(Path.Combine(dossier, "04_obus_explosif_maisons.png"));
            yield return new WaitForSeconds(1.2f);

            // 05 : Catapultes + sape complète de la base du donjon -> effondrement gravitaire massif!
            PoserCameraCapture(new Vector3(-22f, Terrain(-22f, 34f) + 14.5f, 34f), new Vector3(1f, 9.5f, 54f), 50f);
            yield return AttendreImages(3);
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(-2.8f, Terrain(-2.8f, 53f) + 2.0f, 53f));
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(0.0f, Terrain(0.0f, 53f) + 2.0f, 53f));
            arsenal.Tirer(TypeArmeSiege.Canon, new Vector3(2.8f, Terrain(2.8f, 53f) + 2.0f, 53f));
            arsenal.Tirer(TypeArmeSiege.Catapulte, new Vector3(0f, Terrain(0f, 54f) + 7f, 54f));
            yield return new WaitForSeconds(0.35f);
            arsenal.Tirer(TypeArmeSiege.ObusExplosif, new Vector3(-1.5f, Terrain(-1.5f, 53f) + 2.0f, 53f));
            arsenal.Tirer(TypeArmeSiege.ObusExplosif, new Vector3(2.0f, Terrain(2.0f, 53f) + 2.0f, 53f));
            yield return new WaitForSeconds(3.95f);
            yield return CapturerImage(Path.Combine(dossier, "05_catapulte_effondrement_donjon.png"));
            yield return new WaitForSeconds(1.4f);

            // 06 : Barrage complet sur la porte, la halle et la chapelle.
            PoserCameraCapture(new Vector3(34f, Terrain(34f, -12f) + 21f, -12f), new Vector3(2f, 6f, 26f), 52f);
            arsenal.Tirer(TypeArmeSiege.Barrage, new Vector3(0f, Terrain(0f, 10.5f) + 3f, 10.5f));
            arsenal.Tirer(TypeArmeSiege.Barrage, new Vector3(14f, Terrain(14f, 38f) + 4f, 38f));
            arsenal.Tirer(TypeArmeSiege.Catapulte, new Vector3(-16f, Terrain(-16f, 38f) + 4f, 38f));
            yield return new WaitForSeconds(2.1f);
            yield return CapturerImage(Path.Combine(dossier, "06_barrage_general.png"));

            // 07 : Vue finale après retombée complète des gravats (avec HUD affiché pour lire les compteurs).
            yield return new WaitForSeconds(4.2f);
            afficherHud = true;
            PoserCameraCapture(new Vector3(-34f, Terrain(-34f, -18f) + 21f, -18f), new Vector3(2f, 6f, 26f), 50f);
            yield return AttendreImages(6);
            yield return CapturerImage(Path.Combine(dossier, "07_ruines_finales.png"));

            // 08 : Vue rapprochée sur la brèche de la porte, les tas de gravats au sol et le bourg dévasté.
            afficherHud = false;
            PoserCameraCapture(new Vector3(-2f, Terrain(-2f, -4f) + 6.5f, -4f), new Vector3(1f, 3.8f, 26f), 54f);
            yield return AttendreImages(6);
            yield return CapturerImage(Path.Combine(dossier, "08_vue_rue_decombres.png"));

            // Rapport chiffré complet.
            gestionnaire.CompterStructures(out int intacts, out int endommages, out int detruits);
            var sb = new StringBuilder();
            sb.AppendLine("RAPPORT DEMO DESTRUCTION PHYSIQUE");
            sb.AppendLine(string.Format(CultureInfo.InvariantCulture, "Structures totales : {0} (intactes={1}, endommagees={2}, detruites={3})",
                gestionnaire.Structures.Count, intacts, endommages, detruits));
            sb.AppendLine("Cellules fracturees : " + gestionnaire.TotalFractures);
            sb.AppendLine("Debris physiques crees : " + gestionnaire.TotalDebrisCrees);
            sb.AppendLine("Debris actifs / figes au sol : " + gestionnaire.DebrisActifs + " / " + gestionnaire.DebrisFiges);
            sb.AppendLine("Effondrements gravitaires en cascade : " + gestionnaire.TotalEffondrements);
            sb.AppendLine("Fractures secondaires sur chute : " + gestionnaire.TotalCollisionsSecondaires);
            sb.AppendLine("Impacts de projectiles : " + gestionnaire.TotalImpactsProjectiles);
            sb.AppendLine("Explosions declenchees : " + gestionnaire.TotalExplosions);
            sb.AppendLine(string.Format(CultureInfo.InvariantCulture, "FPS lisse : {0:F1}", fpsLisse));
            foreach (var st in gestionnaire.Structures)
                sb.AppendLine(string.Format(CultureInfo.InvariantCulture, "  - {0} ({1}) : {2:P0} intact ({3}/{4} cellules)",
                    st.nomBatiment, st.categorie, st.RatioIntact, st.NombreIntactes, st.NombreCellules));
            File.WriteAllText(Path.Combine(dossier, "rapport.txt"), sb.ToString(), new UTF8Encoding(false));
            Debug.Log("DEMO_DESTRUCTION_OK " + dossier);
            yield return AttendreImages(4);
            Application.Quit(0);
        }

        void PoserCameraCapture(Vector3 pos, Vector3 vers, float champ)
        {
            camAutoPos = pos;
            camAutoVers = vers;
            if (ville.vue != null)
            {
                ville.vue.fieldOfView = champ;
                ville.vue.transform.position = pos;
                ville.vue.transform.LookAt(vers);
            }
        }

        static IEnumerator AttendreImages(int n)
        {
            for (int i = 0; i < n; i++) yield return null;
        }

        IEnumerator CapturerImage(string chemin)
        {
            ScreenCapture.CaptureScreenshot(chemin);
            for (int i = 0; i < 4; i++) yield return null;
            Debug.Log("CAPTURE_DESTRUCTION " + chemin);
        }

        void PreparerStylesGui()
        {
            if (stylePanneau != null) return;
            texFond = TexUnie(new Color(0.08f, 0.075f, 0.07f, 0.86f));
            texFondActif = TexUnie(new Color(0.58f, 0.24f, 0.10f, 0.94f));
            texBord = TexUnie(new Color(0.76f, 0.62f, 0.34f, 0.85f));
            texAlerte = TexUnie(new Color(0.72f, 0.18f, 0.10f, 0.92f));

            stylePanneau = new GUIStyle(GUI.skin.box) { normal = { background = texFond, textColor = new Color(0.94f, 0.90f, 0.82f) }, padding = new RectOffset(14, 14, 10, 10) };
            styleTitre = new GUIStyle(GUI.skin.label) { fontSize = 16, fontStyle = FontStyle.Bold, normal = { textColor = new Color(0.95f, 0.82f, 0.48f) } };
            styleTexte = new GUIStyle(GUI.skin.label) { fontSize = 13, richText = true, normal = { textColor = new Color(0.92f, 0.89f, 0.84f) } };
            styleBouton = new GUIStyle(GUI.skin.button) { fontSize = 13, fontStyle = FontStyle.Bold, normal = { background = texFond, textColor = new Color(0.93f, 0.89f, 0.82f) }, hover = { background = texFondActif, textColor = Color.white } };
            styleBoutonActif = new GUIStyle(styleBouton) { normal = { background = texFondActif, textColor = new Color(1f, 0.96f, 0.84f) } };
            styleBadge = new GUIStyle(GUI.skin.box) { fontSize = 13, fontStyle = FontStyle.Bold, alignment = TextAnchor.MiddleCenter, normal = { background = texAlerte, textColor = Color.white } };
        }

        Texture2D TexUnie(Color c)
        {
            var t = new Texture2D(1, 1);
            t.SetPixel(0, 0, c);
            t.Apply();
            aDetruire.Add(t);
            return t;
        }

        void OnGUI()
        {
            if (!bati || !afficherHud) return;
            PreparerStylesGui();

            // Panneau télémétrie en haut à gauche.
            gestionnaire.CompterStructures(out int intacts, out int endommages, out int detruits);
            GUILayout.BeginArea(new Rect(18, 16, 370, 206), stylePanneau);
            GUILayout.Label("FORGE — TEST DE DESTRUCTION PHYSIQUE", styleTitre);
            GUILayout.Label($"Bâtiments : <b>{intacts}</b> intacts  ·  <color=#f0b35a><b>{endommages}</b> endommagés</color>  ·  <color=#ef6351><b>{detruits}</b> détruits</color>", styleTexte);
            GUILayout.Label($"Cellules fracturées : <b>{gestionnaire.TotalFractures}</b>   ·   Effondrements : <b>{gestionnaire.TotalEffondrements}</b>", styleTexte);
            GUILayout.Label($"Débris actifs / au sol : <b>{gestionnaire.DebrisActifs}</b> / <b>{gestionnaire.DebrisFiges}</b>   ·   Chutes brisées : <b>{gestionnaire.TotalCollisionsSecondaires}</b>", styleTexte);
            GUILayout.Label($"Impacts : <b>{gestionnaire.TotalImpactsProjectiles}</b>   ·   Explosions : <b>{gestionnaire.TotalExplosions}</b>   ·   <b>{fpsLisse:F0}</b> img/s", styleTexte);
            GUILayout.Space(4);
            GUILayout.Label("<color=#cfc4ad>Clic gauche : tirer  ·  ZQSD : bouger  ·  Clic droit : tourner  ·  Molette : zoom</color>", styleTexte);
            GUILayout.EndArea();

            // Badges d'état en haut à droite.
            float bx = Screen.width - 210f;
            if (ralenti)
            {
                GUI.Box(new Rect(bx, 16, 192, 30), "RALENTI PHYSIQUE 0,25×", styleBadge);
                bx -= 202f;
            }
            if (demoAutoEnCours)
            {
                GUI.Box(new Rect(bx, 16, 192, 30), "DÉMO SIÈGE EN COURS", styleBadge);
            }

            // Barre d'armes et actions en bas de l'écran.
            float largeurBarre = 1040f;
            float x0 = Mathf.Max(12f, (Screen.width - largeurBarre) * 0.5f);
            GUILayout.BeginArea(new Rect(x0, Screen.height - 74f, Mathf.Min(largeurBarre, Screen.width - 24f), 60f), stylePanneau);
            GUILayout.BeginHorizontal();
            BoutonArme("[1] Canon", TypeArmeSiege.Canon);
            BoutonArme("[2] Obus explosif", TypeArmeSiege.ObusExplosif);
            BoutonArme("[3] Catapulte", TypeArmeSiege.Catapulte);
            BoutonArme("[4] Salve balles", TypeArmeSiege.Balles);
            BoutonArme("[5] Barrage total", TypeArmeSiege.Barrage);
            GUILayout.Space(12);
            if (GUILayout.Button(ralenti ? "[Espace] Normal" : "[Espace] Ralenti", ralenti ? styleBoutonActif : styleBouton, GUILayout.Height(36))) BasculerRalenti();
            if (GUILayout.Button(demoAutoEnCours ? "[B] Stop démo" : "[B] Démo auto", demoAutoEnCours ? styleBoutonActif : styleBouton, GUILayout.Height(36))) BasculerDemoAuto();
            if (GUILayout.Button("[R] Reconstruire", styleBouton, GUILayout.Height(36))) { ArreterDemoAuto(); BatirLeBourg(); }
            if (GUILayout.Button(enHiver ? "[T] Automne" : "[T] Hiver", styleBouton, GUILayout.Height(36))) BasculerSaison();
            GUILayout.EndHorizontal();
            GUILayout.EndArea();
        }

        void BoutonArme(string titre, TypeArmeSiege arme)
        {
            if (GUILayout.Button(titre, armeActive == arme ? styleBoutonActif : styleBouton, GUILayout.Height(36)))
                armeActive = arme;
        }

        void OnDestroy()
        {
            Time.timeScale = 1f;
            Time.fixedDeltaTime = 0.02f;
            Physics.defaultSolverIterations = iterAvant;
            Physics.defaultSolverVelocityIterations = velIterAvant;
            Physics.bounceThreshold = seuilRebondAvant;
            for (int i = 0; i < aDetruire.Count; i++)
                if (aDetruire[i] != null) Destroy(aDetruire[i]);
            aDetruire.Clear();
        }
    }
}
