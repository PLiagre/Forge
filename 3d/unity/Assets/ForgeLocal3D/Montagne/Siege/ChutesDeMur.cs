using System;
using System.Collections.Generic;
using System.Diagnostics;
using Forge.Montagne.Destruction;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.SceneManagement;
using Random = Unity.Mathematics.Random;
using ScenePhysique = UnityEngine.SceneManagement.Scene;

namespace Forge.Montagne
{
    // Un pan de mur qui cède. Le monde a dit lequel, et à quel pas ; ici ses pierres tombent. Ses modules sont rompus d'avance en blocs : quand il s'ouvre, ils se descellent
    // du milieu vers les bords, versent, se heurtent et roulent dans une physique à eux, à l'heure de la bataille ou, dans la ville qu'on visite, à la leur. Il en reste l'éboulis de `Remparts`, celui que la ville gardera, et
    // quelques blocs au-dehors, à l'écart du passage.
    public sealed class ChutesDeMur : MonoBehaviour
    {
        const float PAS = 1 / 60f; const int PAS_PAR_IMAGE = 10;             // d'un calcul de la physique à l'autre ; ce qu'une image en rattrape au plus
        const float LARGE = Remparts.BRECHE / 2, DESCELLE = 0.55f, MONTE = 1.5f; // la demi-largeur d'une brèche ; du milieu à ses bords, le temps que met la rupture ; celui que met l'éboulis à paraître
        const float POUSSIERE = 1.9f, RETIRE = 0.42f, AU_PLUS = 11;          // combien de temps un mur fume ; de combien un bloc s'enfonce par seconde ; après quoi rien ne bouge plus
        const float PASSAGE = 4.6f, ENFOUI = 2.4f;                          // de part et d'autre du milieu, ce que des hommes franchissent ; d'où monte l'éboulis
        const float MORTIER = 0.27f;                                        // la blancheur de sa poussière, de la terre à la neige
        const double PAR_IMAGE_MS = 2;                                      // ce que la rupture d'un pan prend à une image, quand rien ne presse

        sealed class Bloc { public GameObject objet; public Rigidbody corps; public Vector3 ou; public float part, repos, bas; public float3 elan, tour; public bool libre, pose, dessous, bois; }
        sealed class Chute
        {
            public PanDeMur pan; public Transform racine; public Collider[] sol; public Mesh relief; public readonly List<Bloc> blocs = new List<Bloc>(); public readonly List<Mesh> mailles = new List<Mesh>(); public IEnumerator<int> rupture; public bool prete; public int entames;
            public double debut = double.NaN; public float fume; public Vector3[] couches; public bool finie; public bool Tombe => !double.IsNaN(debut);
        }

        VilleDeMontagne ville; Func<float, float, float> sol; Poussiere poussiere; EffetsDestruction effets; GestionnaireDebris debris; ScenePhysique scene; PhysicsScene physique; readonly List<Chute> chutes = new List<Chute>(); Random alea = new Random(90001); float reste; double temps;
        static int numero;
        public bool Menee;                                                  // une bataille donne l'heure par `Avancer`
        public int Preparees { get { int n = 0; foreach (var c in chutes) if (c.prete) n++; return n; } }
        public int EnMouvement { get { int n = 0; foreach (var c in chutes) if (c.Tombe) foreach (var b in c.blocs) if (b.libre && !b.pose) n++; return n; } }

        public void Preparer(Shader effet, VilleDeMontagne ville, Func<float, float, float> sol, Poussiere poussiere)
        {
            this.ville = ville; this.sol = sol; this.poussiere = poussiere; scene = SceneManager.CreateScene("Chutes de mur " + ++numero, new CreateSceneParameters(LocalPhysicsMode.Physics3D)); physique = scene.GetPhysicsScene();
            var go = new GameObject("Fracas") { layer = gameObject.layer }; SceneManager.MoveGameObjectToScene(go, scene); debris = go.AddComponent<GestionnaireDebris>(); effets = go.AddComponent<EffetsDestruction>(); effets.Preparer(effet); effets.Souffle = AuChoc;
        }

        // Le monde bat ce pan, ou l'a entamé : qu'il soit prêt à tomber, avec les impacts qu'il porte aujourd'hui.
        public void Guetter(PanDeMur pan)
        {
            if (pan == null || pan.Perce) return; var c = chutes.Find(x => x.pan == pan); if (c != null && (c.Tombe || c.entames == pan.Entames)) return; if (c != null) { Rendre(c); chutes.Remove(c); } Preparer(pan);
        }
        Chute Preparer(PanDeMur pan) { var c = new Chute { pan = pan, entames = pan.Entames }; c.rupture = Rompre(c); chutes.Add(c); return c; }

        // On change d'instant : ce qui tombait est tombé.
        public void Oublier() { foreach (var c in chutes) { if (c.Tombe && !c.finie) Asseoir(c); Rendre(c); } chutes.Clear(); reste = 0; }

        // Ce pan se relève : ce qui en était tombé s'en va.
        public void Oublier(PanDeMur pan) { var c = chutes.Find(x => x.pan == pan); if (c == null) return; Rendre(c); chutes.Remove(c); }

        void Update()
        {
            if (!Menee) Avancer(temps + Time.deltaTime, Time.deltaTime); var montre = Stopwatch.StartNew(); foreach (var c in chutes) while (!c.prete) { c.prete = !c.rupture.MoveNext(); if (montre.Elapsed.TotalMilliseconds > PAR_IMAGE_MS) return; }
        }

        // ---------- La rupture ----------

        // Les blocs de chaque module que la brèche emporte, immobiles à leur place. Un bloc par appel.
        IEnumerator<int> Rompre(Chute c)
        {
            var p = c.pan; var (gauche, droite) = p.Rompus(Remparts.BRECHE); float etire = p.pas / Ouvrages.COURTINE; float2 o = p.a + p.Sens * p.debut; var kit = ville.Kit; float milieu = p.Longueur / 2 - p.debut; var r = new Random(math.max(1u, p.graine * 1664525u + 7));
            var racine = new GameObject("Chute de " + p.nom) { layer = gameObject.layer }; racine.SetActive(false); SceneManager.MoveGameObjectToScene(racine, scene); c.racine = racine.transform; c.racine.SetPositionAndRotation(new Vector3(o.x, p.pieds[0], o.y), Quaternion.Euler(0, CiteDeMontagne.Lacet(p.Sens), 0)); yield return 0;
            foreach (int _ in Terrasser(c, milieu, (gauche * p.pas, (droite + 1) * p.pas))) yield return 0;
            for (int k = gauche; k <= droite; k++)
            {
                float leve = p.pieds[k] - p.pieds[0]; var module = Ouvrages.Courtine(kit, 1, p.graine, _ => 0, p.hourde, k, p.Entame); yield return 0;
                foreach (var m in MorceauxDeMur.Rompre(kit, module, 0, math.hash(new uint2(p.graine, (uint)k + 1))))
                {
                    // Aux deux bords, ce que le moignon garde reste debout : il descend par gradins du chemin de ronde au sol.
                    float garde = 0.45f * m.centre.y + 0.15f; if (m.maille == null || (k == gauche && Ouvrages.COURTINE - m.centre.x > garde) || (k == droite && m.centre.x > garde)) { yield return 0; continue; }
                    for (int i = 0; i < m.maille.sommets.Count; i++) { var s = m.maille.sommets[i]; s.position.x *= etire; m.maille.sommets[i] = s; }
                    var matiere = m.bois ? MatierePhysique.BoisCharpente : MatierePhysique.PierreRempart; float masse = DecoupeMaillage.EstimerMasse(m.maille, matiere); var maille = m.maille.VersMesh("Bloc"); c.mailles.Add(maille); Physics.BakeMesh(maille.GetInstanceID(), true); yield return 0;
                    var b = new Bloc { objet = new GameObject(m.bois ? "Bois" : "Bloc") { layer = gameObject.layer }, bois = m.bois }; var t = b.objet.transform; t.SetParent(c.racine, false); b.ou = new Vector3((k * Ouvrages.COURTINE + m.centre.x) * etire, leve + m.centre.y, m.centre.z); t.localPosition = b.ou;
                    b.objet.AddComponent<DebrisPhysique>().Initialiser(null, maille, matiere, MatierePhysique.CoucheInterieure(kit.Matieres, matiere), new Color32(200, 196, 188, 255), ville.QuiBouge, masse, 1, 0, 0, Vector3.zero, Vector3.zero); b.corps = b.objet.GetComponent<Rigidbody>(); b.corps.isKinematic = true; b.corps.interpolation = RigidbodyInterpolation.None; b.corps.maxDepenetrationVelocity = 0.4f; Resserrer(b, maille, matiere);
                    Regler(b, b.ou.x - milieu, m.centre.y, Sol(c, b.ou.x, b.ou.z) + Remparts.Hauteur(b.ou.x - milieu, b.ou.z), r.NextFloat4()); c.blocs.Add(b); yield return 0;
                }
            }
        }

        // Les cassures de deux voisins s'emboîtent : ils se heurtent un peu en deçà de ce qu'on voit d'eux, sans quoi la physique les écarte en les jetant en l'air.
        static void Resserrer(Bloc b, Mesh maille, ProprietesMatiere matiere)
        {
            DestroyImmediate(b.objet.GetComponent<Collider>()); var choc = new GameObject("Choc") { layer = b.objet.layer }; choc.transform.SetParent(b.objet.transform, false); choc.transform.localScale = Vector3.one * 0.88f; var materiau = MatierePhysique.MaterielPhysique(matiere); var t = maille.bounds.size;
            if (!b.bois && math.cmin((float3)t) > 0.08f) { var m = choc.AddComponent<MeshCollider>(); m.convex = true; m.sharedMesh = maille; m.sharedMaterial = materiau; } else { var boite = choc.AddComponent<BoxCollider>(); boite.center = maille.bounds.center; boite.size = Vector3.Max(t, new Vector3(0.14f, 0.14f, 0.14f)); boite.sharedMaterial = materiau; }
        }

        // Quand un bloc se descelle, et vers où il verse. `x` : d'où il est au milieu de la brèche ; `h` : à quelle hauteur du mur ; `tas` : le dessus de l'éboulis, sous lui.
        void Regler(Bloc b, float x, float h, float tas, float4 hasard)
        {
            float bord = math.saturate(math.abs(x) / LARGE), haut = math.saturate(h / Ouvrages.CHEMIN); b.dessous = !b.bois && b.ou.y < tas + 0.35f; b.part = DESCELLE * math.pow(bord, 1.3f) + 0.16f * haut + 0.12f * hasard.x;
            // Un mur battu verse au-dehors ; ce qu'il a de plus en arrière retombe parfois vers la ville.
            bool dedans = b.ou.z > Ouvrages.EPAISSEUR * 0.5f && hasard.y < 0.55f; float pousse = dedans ? 0.3f + 1.5f * haut : -(0.5f + 2.3f * haut); b.elan = new float3((hasard.z - 0.5f) * 0.9f, 0, pousse * math.lerp(0.75f, 1.25f, hasard.w)); b.tour = new float3((dedans ? 1 : -1) * (0.25f + 0.9f * haut), (hasard.w - 0.5f) * 0.8f, (hasard.z - 0.5f) * 0.8f);
        }

        // Ce sur quoi il tombe : le sol et l'éboulis qui le couvrira, et ses deux moignons, qui restent debout.
        IEnumerable<int> Terrasser(Chute c, float milieu, (float a, float b) trou)
        {
            const float MAILLE = 0.75f; const int N = 65, M = 57; float x0 = milieu - (N - 1) * MAILLE / 2, z0 = -(M - 1) * MAILLE * 0.56f; var points = new Vector3[N * M]; var faces = new int[(N - 1) * (M - 1) * 6];
            for (int j = 0, f = 0; j < M; j++) { for (int i = 0; i < N; i++) { float x = x0 + i * MAILLE, z = z0 + j * MAILLE; points[j * N + i] = new Vector3(x, Sol(c, x, z) + Remparts.Hauteur(x - milieu, z), z); if (i == N - 1 || j == M - 1) continue; int q = j * N + i; faces[f++] = q; faces[f++] = q + N; faces[f++] = q + 1; faces[f++] = q + 1; faces[f++] = q + N; faces[f++] = q + N + 1; } if (j % 8 == 7) yield return 0; }
            c.relief = new Mesh { name = "Sol de la brèche", hideFlags = HideFlags.DontSave }; c.relief.SetVertices(points); c.relief.SetTriangles(faces, 0); Physics.BakeMesh(c.relief.GetInstanceID(), false); yield return 0;
            var tout = new GameObject("Sol") { layer = gameObject.layer }; tout.transform.SetParent(c.racine, false); var sol = tout.AddComponent<MeshCollider>(); sol.sharedMesh = c.relief; sol.sharedMaterial = MatierePhysique.MaterielSol(); c.sol = new Collider[3]; c.sol[0] = sol;
            for (int cote = 0; cote < 2; cote++) { var b = tout.AddComponent<BoxCollider>(); float haut = Ouvrages.CHEMIN + 1.5f; b.size = new Vector3(7, haut + 4, Ouvrages.EPAISSEUR); b.center = new Vector3(cote == 0 ? trou.a - 3.5f - 0.25f : trou.b + 3.5f + 0.25f, haut / 2 - 2 + c.pan.pieds[c.pan.pieds.Length / 2] - c.pan.pieds[0], Ouvrages.EPAISSEUR / 2); b.sharedMaterial = MatierePhysique.MaterielSol(); c.sol[cote + 1] = b; }
        }
        // L'altitude du sol dans le repère du pan.
        float Sol(Chute c, float x, float z) { float2 q = c.pan.Ou(c.pan.debut + x, z); return sol(q.x, q.y) - c.pan.pieds[0]; }

        // ---------- La chute ----------

        public void Tomber(PanDeMur pan) => Tomber(pan, temps);
        // Ce pan vient de s'ouvrir : ses deux moignons et son éboulis sont dressés, ses blocs prennent la place de ce qui manque.
        public void Tomber(PanDeMur pan, double instant)
        {
            var c = chutes.Find(x => x.pan == pan) ?? Preparer(pan); if (c.Tombe) return; while (!c.prete) c.prete = !c.rupture.MoveNext();
            c.debut = instant; c.racine.gameObject.SetActive(true); c.couches = new Vector3[pan.eboulis.Count]; for (int i = 0; i < c.couches.Length; i++) c.couches[i] = pan.eboulis[i].objet.transform.position; Lever(c, 0);
            float2 m = pan.Milieu; var ou = new Vector3(m.x, sol(m.x, m.y) + 3, m.y); effets.EffetEcroulement(ou, 1); effets.AjouterSecousse(ou, 1.05f);
        }

        // `duree` secondes de plus.
        public void Avancer(double instant, float duree)
        {
            temps = poussiere.Instant = instant; if (duree <= 0) return; bool bouge = false;
            foreach (var c in chutes) if (c.Tombe && !c.finie) { bouge = true; float t = (float)(instant - c.debut); Desceller(c, t); Fumer(c, t, duree); Lever(c, t); }
            if (!bouge) { reste = 0; return; } reste = math.min(reste + duree, PAS * PAS_PAR_IMAGE); while (reste >= PAS) { reste -= PAS; physique.Simulate(PAS); } foreach (var c in chutes) if (c.Tombe && !c.finie) Poser(c, (float)(instant - c.debut), duree);
        }

        void Desceller(Chute c, float t)
        {
            foreach (var b in c.blocs)
            {
                if (b.dessous) { if (b.objet.activeSelf) { float part = math.saturate((t - b.part * 0.5f) / MONTE); b.objet.transform.localPosition = b.ou - new Vector3(0, 1.1f * part * part, 0); if (part >= 1) b.objet.SetActive(false); } continue; } // l'éboulis monte sur lui
                if (b.libre || t < b.part) continue; b.libre = true; b.corps.isKinematic = false; b.corps.linearVelocity = c.racine.rotation * (Vector3)b.elan; b.corps.angularVelocity = c.racine.rotation * (Vector3)b.tour;
            }
        }

        // L'éboulis monte du sol à mesure que les pierres y tombent.
        void Lever(Chute c, float t)
        {
            for (int i = 0; i < c.couches.Length; i++) { float retard = i == 0 ? 0.15f : 0.7f + 0.09f * (i * 7 % 11), part = math.saturate((t - retard) / (i == 0 ? MONTE : 0.5f)); c.pan.eboulis[i].objet.transform.position = c.couches[i] - new Vector3(0, (i == 0 ? ENFOUI : 0.7f) * math.pow(1 - part, 2), 0); }
        }

        // Un bloc qui ne roule plus reste où il est, au-dehors et à l'écart du passage ; ailleurs il s'enfonce dans l'éboulis, tant que la poussière est là.
        void Poser(Chute c, float t, float duree)
        {
            bool reste = false; float milieu = c.pan.Longueur / 2 - c.pan.debut;
            foreach (var b in c.blocs)
            {
                if (b.dessous) { reste |= b.objet.activeSelf; continue; } if (!b.objet.activeSelf) continue; var ou = b.objet.transform.localPosition;
                if (!b.pose)
                {
                    reste = true; if (!b.libre) continue; if (ou.y < -40) { b.objet.SetActive(false); continue; } b.repos = b.corps.linearVelocity.sqrMagnitude < 0.05f && b.corps.angularVelocity.sqrMagnitude < 0.12f ? b.repos + duree : 0; if (b.repos < 0.5f && t < AU_PLUS) continue;
                    b.pose = true; b.corps.isKinematic = true; b.repos = ou.z < -0.6f && math.abs(ou.x - milieu) > PASSAGE ? -1 : 0; var boite = b.objet.GetComponent<MeshRenderer>().bounds; b.bas = boite.size.y + 0.15f; continue;
                }
                if (b.repos < 0) continue; reste = true; b.repos += RETIRE * duree; b.objet.transform.localPosition = ou - new Vector3(0, RETIRE * duree, 0); if (b.repos > b.bas) b.objet.SetActive(false);
            }
            if (reste || t < POUSSIERE + MONTE) return; Asseoir(c);
        }
        void Asseoir(Chute c) { Lever(c, 99); c.finie = true; foreach (var q in c.sol) q.enabled = false; }

        // ---------- Ce qui se lève ----------

        // Le mortier s'envole : un rouleau au ras du sol de part et d'autre, une colonne au-dessus de ce qui tombe.
        void Fumer(Chute c, float t, float duree)
        {
            if (t > POUSSIERE) return; c.fume += duree * 150 * math.pow(1 - t / POUSSIERE, 0.8f); float2 sens = c.pan.Sens, dedans = c.pan.Dedans;
            for (; c.fume >= 1; c.fume--)
            {
                float x = alea.NextFloat(-1, 1) * (LARGE + 0.8f); bool rouleau = alea.NextFloat() < 0.55f; float cote = alea.NextFloat() < 0.62f ? -1 : 1; float2 q = c.pan.Milieu + sens * x + dedans * (rouleau ? (cote < 0 ? -0.8f : 2.6f) : alea.NextFloat(-0.5f, 2.3f)); float bas = sol(q.x, q.y), chute = math.max(0, Ouvrages.CHEMIN - 4.9f * t * t);
                float2 vers = rouleau ? dedans * cote * alea.NextFloat(3.5f, 10) + sens * (x * 0.35f + alea.NextFloat(-1, 1)) : alea.NextFloat2(-1.4f, 1.4f); float monte = rouleau ? alea.NextFloat(0.2f, 1.3f) : alea.NextFloat(0.8f, 3.6f);
                poussiere.Souffler(new float3(q.x, bas + (rouleau ? 0.4f : alea.NextFloat(0.5f, 1.5f + chute)), q.y), new float3(vers.x, monte, vers.y), alea.NextFloat(1.5f, 2.9f), alea.NextFloat(8, 17), alea.NextFloat(0.42f, 0.75f), MORTIER, temps);
            }
        }

        // La poussière d'un choc, telle que la destruction la demande : la nôtre prend la lumière du champ. Un bois n'en lève guère.
        void AuChoc(Vector3 ou, Vector3 normale, Color couleur, float force)
        {
            int n = 1 + (int)(force * 2.5f); for (int k = 0; k < n; k++) { float3 e = (float3)normale * (0.6f + 1.6f * force) + alea.NextFloat3(-1, 1) * (0.5f + 1.3f * force); e.y = math.abs(e.y) * 0.7f + 0.2f; poussiere.Souffler((float3)ou + alea.NextFloat3(-0.3f, 0.3f), e, 0.5f + 1.1f * force, 2.5f + 5 * force * alea.NextFloat(0.6f, 1), 0.2f + 0.35f * force, couleur.grayscale > 0.6f ? MORTIER : 0.15f, temps); }
        }

        // Un coup porté à un ouvrage sans l'abattre : un bélier sur ses vantaux, une pierre sur un mur. `vers` : d'où il vient.
        public void Frapper(Vector3 ou, Vector3 vers, bool bois, float force)
        {
            var p = bois ? MatierePhysique.BoisCharpente : MatierePhysique.PierreRempart; effets.EmettreEclatsImpact(ou, vers, p, MatierePhysique.CoucheInterieure(ville.Kit.Matieres, p), new Color32(190, 180, 165, 255), ville.QuiBouge, (int)math.lerp(2, 9, force)); effets.JouerSonChoc(ou, p.famille, math.lerp(0.5f, 1, force)); effets.AjouterSecousse(ou, 0.12f + 0.4f * force); AuChoc(ou, vers, p.couleurPoussiere, 0.3f + 0.7f * force);
        }

        // Le bras d'une machine s'abat : on l'entend.
        public void Lancer(Vector3 ou) => effets.EffetTirCatapulte(ou);

        void Rendre(Chute c) { if (c.racine != null) Destroy(c.racine.gameObject); foreach (var m in c.mailles) Destroy(m); if (c.relief != null) Destroy(c.relief); }
        void OnDestroy() { foreach (var c in chutes) Rendre(c); chutes.Clear(); if (scene.IsValid() && scene.isLoaded) SceneManager.UnloadSceneAsync(scene); }
    }
}
