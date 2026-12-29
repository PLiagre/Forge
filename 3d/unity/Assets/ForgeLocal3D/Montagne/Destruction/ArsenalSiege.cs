using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne.Destruction
{
    public enum TypeArmeSiege
    {
        Canon = 0,         // Boulet en fer rapide : perce et ouvre des brèches nettes
        ObusExplosif = 1,  // Mortier explosif : forte détonation, onde de choc, feu et cratère
        Catapulte = 2,     // Lourd rocher (120 kg) en cloche : écrase toitures, rebondit et roule
        Balles = 3,        // Salve de balles / couleuvrine : impacts multiples, éclats, criblage
        Barrage = 4,       // Salve combinée de toutes les pièces sur la zone visée
    }

    // Paramètres physiques d'une munition de siège.
    public readonly struct FicheProjectile
    {
        public readonly TypeArmeSiege arme;
        public readonly string nom;
        public readonly float masse;           // kg
        public readonly float rayon;           // m
        public readonly float vitesseTir;      // m/s
        public readonly float flecheArc;       // hauteur additionnelle de l'arc balistique (m)
        public readonly float degatsDirects;
        public readonly float impulsionDirecte;
        public readonly float rayonExplosion;  // m
        public readonly float degatsExplosion;
        public readonly float impulsionExplosion;
        public readonly float suie;
        public readonly bool grosseExplosion;
        public readonly bool incendiaire;
        public readonly bool surPenetration;   // un boulet rapide traverse les murs minces
        public readonly bool devientRocher;    // un rocher de catapulte continue à rouler/écraser

        public FicheProjectile(
            TypeArmeSiege arme, string nom, float masse, float rayon, float vitesseTir, float flecheArc,
            float degatsDirects, float impulsionDirecte, float rayonExplosion, float degatsExplosion,
            float impulsionExplosion, float suie, bool grosseExplosion, bool incendiaire,
            bool surPenetration, bool devientRocher)
        {
            this.arme = arme; this.nom = nom; this.masse = masse; this.rayon = rayon;
            this.vitesseTir = vitesseTir; this.flecheArc = flecheArc;
            this.degatsDirects = degatsDirects; this.impulsionDirecte = impulsionDirecte;
            this.rayonExplosion = rayonExplosion; this.degatsExplosion = degatsExplosion;
            this.impulsionExplosion = impulsionExplosion; this.suie = suie;
            this.grosseExplosion = grosseExplosion; this.incendiaire = incendiaire;
            this.surPenetration = surPenetration; this.devientRocher = devientRocher;
        }
    }

    // Mathématiques balistiques pures (calcul de vitesse initiale exacte pour toucher une cible, échantillonnage de courbe).
    public static class Balistique
    {
        public const float GRAVITE = 9.81f;

        // Calcule le vecteur vitesse initial pour relier `depart` à `cible` avec une hauteur de sommet supplémentaire `fleche`.
        public static Vector3 VitessePourAtteindre(Vector3 depart, Vector3 cible, float vitesseRef, float flecheArc, out float tempsVol)
        {
            Vector3 diff = cible - depart;
            Vector3 diffXZ = new Vector3(diff.x, 0f, diff.z);
            float distXZ = diffXZ.magnitude;
            float sommetY = Mathf.Max(depart.y, cible.y) + Mathf.Max(0.25f, flecheArc);
            float hMontee = Mathf.Max(0.05f, sommetY - depart.y);
            float hDescente = Mathf.Max(0.05f, sommetY - cible.y);

            if (flecheArc <= 0.6f)
            {
                // Tir tendu (canon / balles) : temps dicté par la vitesse initiale réelle, léger relèvement contre la gravité.
                tempsVol = Mathf.Clamp(diff.magnitude / Mathf.Max(15f, vitesseRef), 0.08f, 3.5f);
                Vector3 v = diff / tempsVol;
                v.y += 0.5f * GRAVITE * tempsVol;
                return v;
            }

            // Tir en cloche (catapulte / mortier) : parabole exacte passant par `sommetY`.
            float vy = Mathf.Sqrt(2f * GRAVITE * hMontee);
            float tMontee = vy / GRAVITE;
            float tDescente = Mathf.Sqrt(2f * hDescente / GRAVITE);
            tempsVol = Mathf.Max(0.25f, tMontee + tDescente);
            Vector3 vXZ = distXZ > 1e-4f ? diffXZ / tempsVol : Vector3.zero;
            return new Vector3(vXZ.x, vy, vXZ.z);
        }

        public static Vector3 PositionALInstant(Vector3 depart, Vector3 vitesseInit, float t)
        {
            return depart + vitesseInit * t + new Vector3(0f, -0.5f * GRAVITE * t * t, 0f);
        }

        // Facteur d'atténuation quadratique de l'onde de choc dans un rayon donné (1 au centre, 0 au bord).
        public static float AttenuationSouffle(float distance, float rayon)
        {
            if (rayon <= 0f || distance >= rayon) return 0f;
            float f = 1f - Mathf.Max(0f, distance) / rayon;
            return f * f;
        }
    }

    // Projectile en vol simulé par balayage continu (`SphereCast` / `Raycast`) pour ne jamais traverser une paroi mince,
    // avec ricochet rasant sur la pierre, sur-pénétration dans le bois et détonation physique à l'impact.
    public sealed class ProjectileSiege : MonoBehaviour
    {
        public FicheProjectile fiche;
        public Material materiauBati;
        public byte coucheRocher;

        Vector3 vitesse;
        float age;
        int penetrationsRestantes;
        bool termine;
        TrailRenderer trainee;

        public void Lancer(FicheProjectile f, Vector3 positionDepart, Vector3 vitesseInitiale, Material matBati, byte couchePierre, Material matTrainee)
        {
            fiche = f;
            vitesse = vitesseInitiale;
            materiauBati = matBati;
            coucheRocher = couchePierre;
            penetrationsRestantes = f.surPenetration ? 2 : 0;
            transform.position = positionDepart;

            // Traînée visuelle (fumée blanche pour boulet, mèche ardente pour obus, trait vif pour balle).
            trainee = gameObject.AddComponent<TrailRenderer>();
            trainee.sharedMaterial = matTrainee;
            trainee.shadowCastingMode = ShadowCastingMode.Off;
            trainee.receiveShadows = false;
            trainee.time = f.arme == TypeArmeSiege.Balles ? 0.14f : f.arme == TypeArmeSiege.Catapulte ? 0.55f : 0.42f;
            trainee.startWidth = f.arme == TypeArmeSiege.Balles ? 0.08f : f.rayon * 1.45f;
            trainee.endWidth = 0.02f;
            var grad = new Gradient();
            if (f.arme == TypeArmeSiege.ObusExplosif)
            {
                grad.SetKeys(
                    new[] { new GradientColorKey(new Color(4f, 1.8f, 0.35f), 0f), new GradientColorKey(new Color(0.25f, 0.22f, 0.20f), 1f) },
                    new[] { new GradientAlphaKey(0.95f, 0f), new GradientAlphaKey(0f, 1f) });
            }
            else if (f.arme == TypeArmeSiege.Balles)
            {
                grad.SetKeys(
                    new[] { new GradientColorKey(new Color(3.5f, 2.6f, 1.2f), 0f), new GradientColorKey(new Color(0.8f, 0.7f, 0.5f), 1f) },
                    new[] { new GradientAlphaKey(0.9f, 0f), new GradientAlphaKey(0f, 1f) });
            }
            else
            {
                grad.SetKeys(
                    new[] { new GradientColorKey(new Color(0.88f, 0.86f, 0.82f), 0f), new GradientColorKey(new Color(0.55f, 0.53f, 0.50f), 1f) },
                    new[] { new GradientAlphaKey(0.55f, 0f), new GradientAlphaKey(0f, 1f) });
            }
            trainee.colorGradient = grad;
        }

        void FixedUpdate()
        {
            if (termine) return;
            float dt = Time.fixedDeltaTime;
            age += dt;
            if (age > 12f || transform.position.y < -40f) { Terminer(); return; }

            Vector3 posAvant = transform.position;
            vitesse += new Vector3(0f, -Balistique.GRAVITE * dt, 0f);
            // Légère traînée aérodynamique réaliste.
            vitesse *= (1f - 0.008f * dt);
            Vector3 deplacement = vitesse * dt;
            float dist = deplacement.magnitude;
            if (dist < 1e-5f) return;

            Vector3 dir = deplacement / dist;
            bool touche = fiche.rayon > 0.14f
                ? Physics.SphereCast(posAvant, fiche.rayon * 0.72f, dir, out RaycastHit hit, dist + 0.06f, ~0, QueryTriggerInteraction.Ignore)
                : Physics.Raycast(posAvant, dir, out hit, dist + 0.06f, ~0, QueryTriggerInteraction.Ignore);

            if (touche)
            {
                transform.position = hit.point;
                TraiterImpact(hit);
            }
            else
            {
                transform.position = posAvant + deplacement;
                transform.Rotate(new Vector3(140f, 95f, 70f) * dt);
            }
        }

        void TraiterImpact(RaycastHit hit)
        {
            if (GestionnaireDebris.Instance != null) GestionnaireDebris.Instance.TotalImpactsProjectiles++;

            Vector3 pt = hit.point;
            Vector3 norm = hit.normal;
            Color poussiere = MatierePhysique.PierreMoellons.couleurPoussiere;

            // Vérifie si un baril de poudre est touché directement.
            var baril = hit.collider.GetComponentInParent<BarilDePoudre>();
            if (baril != null)
            {
                baril.Declencher(0.01f);
            }

            // Accessoire physique (charrette, caisse, tonneau).
            var acc = hit.collider.GetComponentInParent<AccessoirePhysique>();
            if (acc != null)
            {
                acc.SubirChoc(pt, vitesse.normalized * fiche.impulsionDirecte * 4f, fiche.degatsDirects);
            }

            // Débris existant déjà libre : transfert direct de quantité de mouvement.
            var rbLibre = hit.collider.attachedRigidbody;
            if (rbLibre != null && !rbLibre.isKinematic)
            {
                rbLibre.AddForceAtPosition(vitesse * fiche.masse * 0.65f, pt, ForceMode.Impulse);
            }

            // Impact direct sur une cellule d'un bâtiment destructible.
            bool traverse = false;
            var recepteur = hit.collider.GetComponent<CelluleReceptrice>();
            if (recepteur != null && recepteur.structure != null)
            {
                bool estBalle = fiche.arme == TypeArmeSiege.Balles;
                int nbSous = estBalle ? 2 : fiche.arme == TypeArmeSiege.ObusExplosif ? 5 : 4;
                bool brisee = recepteur.structure.SubirImpactDirect(
                    recepteur.indexCellule, pt, norm, vitesse,
                    fiche.degatsDirects, fiche.impulsionDirecte, fiche.suie,
                    nbSous, estBalle || fiche.arme == TypeArmeSiege.Canon,
                    estBalle ? 0.24f : 0.72f);

                // Sur-pénétration d'un boulet de canon rapide ayant pulvérisé un mur : il traverse la pièce!
                if (brisee && penetrationsRestantes > 0 && vitesse.magnitude > 28f)
                {
                    penetrationsRestantes--;
                    vitesse *= 0.64f;
                    transform.position = pt + vitesse.normalized * 0.9f;
                    traverse = true;
                }
            }

            // Effets et explosion à l'impact.
            if (fiche.arme == TypeArmeSiege.Balles)
            {
                EffetsDestruction.Instance?.EffetImpactBalle(pt, norm, poussiere);
                if (recepteur == null && hit.collider != null)
                    EffetsDestruction.Instance?.PoserMarqueImpact(pt, norm, 0.22f, hit.collider.transform, poussiere);
                Terminer();
                return;
            }

            // Explosion / souffle sur impact (canon, obus explosif, catapulte).
            ArsenalSiege.AppliquerExplosionGlobale(
                pt, norm, fiche.rayonExplosion, fiche.degatsExplosion,
                fiche.impulsionExplosion, fiche.suie, fiche.grosseExplosion, fiche.incendiaire);

            if (traverse) return;

            // Ricochet d'un boulet de canon arrivant en incidence rasante sur la pierre ou le sol.
            float cosIncidence = Mathf.Abs(Vector3.Dot(vitesse.normalized, norm));
            if (fiche.arme == TypeArmeSiege.Canon && cosIncidence < 0.36f && vitesse.magnitude > 24f && penetrationsRestantes > 0)
            {
                penetrationsRestantes--;
                vitesse = Vector3.Reflect(vitesse, norm) * 0.58f;
                transform.position = pt + norm * (fiche.rayon + 0.15f);
                return;
            }

            // Un rocher de catapulte continue à rouler et rebondir comme un vrai bloc de 120 kg!
            if (fiche.devientRocher && materiauBati != null)
            {
                ConvertirEnRocherPhysique(pt + norm * (fiche.rayon + 0.1f), Vector3.Reflect(vitesse, norm) * 0.32f + vitesse * 0.25f);
            }

            Terminer();
        }

        void ConvertirEnRocherPhysique(Vector3 pos, Vector3 vel)
        {
            var mesh = DecoupeMaillage.CreerBlocIrregulier(coucheRocher, new Color32(162, 156, 146, 255), fiche.rayon * 1.15f, (uint)(Time.frameCount * 97 + 13));
            GestionnaireDebris.Instance?.SuivreMaillage(mesh);
            var go = new GameObject("RocherCatapulte_Sol");
            go.transform.position = pos;
            var d = go.AddComponent<DebrisPhysique>();
            d.Initialiser(null, mesh, MatierePhysique.PierreRempart, coucheRocher, new Color32(162, 156, 146, 255),
                materiauBati, fiche.masse, 1, 0.18f, 0f, vel, UnityEngine.Random.insideUnitSphere * 6f);
        }

        void Terminer()
        {
            termine = true;
            foreach (var r in GetComponentsInChildren<MeshRenderer>()) r.enabled = false;
            Destroy(gameObject, trainee != null ? trainee.time + 0.05f : 0.05f);
        }
    }

    // Arsenal complet de siège : 5 modes de tir, engins de siège visibles sur la crête, animation de bras
    // de catapulte et onde de choc globale affectant tous les bâtiments, débris et barils de poudre.
    public sealed class ArsenalSiege : MonoBehaviour
    {
        public static readonly FicheProjectile Canon = new FicheProjectile(
            TypeArmeSiege.Canon, "Canon (Boulet 18 kg)", 18f, 0.22f, 84f, 0.45f,
            195f, 22f, 3.6f, 120f, 16f, 0.35f, false, false, true, false);

        public static readonly FicheProjectile ObusExplosif = new FicheProjectile(
            TypeArmeSiege.ObusExplosif, "Mortier (Obus explosif)", 26f, 0.28f, 40f, 16f,
            240f, 28f, 8.2f, 290f, 36f, 0.92f, true, true, false, false);

        public static readonly FicheProjectile Catapulte = new FicheProjectile(
            TypeArmeSiege.Catapulte, "Catapulte (Rocher 120 kg)", 120f, 0.62f, 34f, 19f,
            320f, 30f, 5.2f, 175f, 22f, 0.22f, false, false, false, true);

        public static readonly FicheProjectile Balles = new FicheProjectile(
            TypeArmeSiege.Balles, "Couleuvrine (Salve de balles)", 0.55f, 0.09f, 128f, 0.2f,
            42f, 7.5f, 0f, 0f, 0f, 0.12f, false, false, false, false);

        public static FicheProjectile Fiche(TypeArmeSiege arme)
        {
            switch (arme)
            {
                case TypeArmeSiege.Canon: return Canon;
                case TypeArmeSiege.ObusExplosif: return ObusExplosif;
                case TypeArmeSiege.Catapulte: return Catapulte;
                case TypeArmeSiege.Balles: return Balles;
                default: return ObusExplosif;
            }
        }

        Material materiauBati;
        Material materiauTrainee;
        Mesh meshBoulet, meshObus, meshRocher, meshBalle;
        byte coucheFer, couchePierre;
        readonly List<Vector3> batteriesCanon = new List<Vector3>();
        readonly List<Vector3> batteriesMortier = new List<Vector3>();
        readonly List<Transform> brasCatapultes = new List<Transform>();
        readonly List<Vector3> batteriesCatapulte = new List<Vector3>();
        readonly List<float> reculsBras = new List<float>();
        readonly List<UnityEngine.Object> aDetruire = new List<UnityEngine.Object>();
        int tourBatterie;

        public void Preparer(KitCharge kit, Material matBati, Shader shaderEffet)
        {
            materiauBati = matBati;
            coucheFer = (byte)kit.Matieres.Indice("fer");
            couchePierre = (byte)kit.Matieres.Indice("rempart");

            materiauTrainee = new Material(shaderEffet) { name = "TraineeProjectile" };
            materiauTrainee.SetFloat("_Mode", 1f);
            materiauTrainee.SetFloat("_Douceur", 0.2f);
            materiauTrainee.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
            materiauTrainee.SetFloat("_DstBlend", (float)BlendMode.One);
            materiauTrainee.SetColor("_Couleur", Color.white);
            aDetruire.Add(materiauTrainee);

            meshBoulet = DecoupeMaillage.CreerBlocIrregulier(coucheFer, new Color32(45, 45, 50, 255), 0.24f, 101);
            meshObus = DecoupeMaillage.CreerBlocIrregulier(coucheFer, new Color32(38, 34, 34, 255), 0.30f, 202);
            meshRocher = DecoupeMaillage.CreerBlocIrregulier(couchePierre, new Color32(165, 160, 150, 255), 0.65f, 303);
            meshBalle = DecoupeMaillage.CreerBlocIrregulier(coucheFer, new Color32(70, 68, 62, 255), 0.09f, 404);
            aDetruire.Add(meshBoulet); aDetruire.Add(meshObus); aDetruire.Add(meshRocher); aDetruire.Add(meshBalle);
        }

        // Construit la batterie d'engins de siège visibles sur la crête sud (canons, mortier, catapultes).
        public void ConstruireBatterie(KitCharge kit, Func<float, float, float> sol)
        {
            batteriesCanon.Clear(); batteriesMortier.Clear(); batteriesCatapulte.Clear(); brasCatapultes.Clear(); reculsBras.Clear();
            byte coucheBois = (byte)kit.Matieres.Indice("poutre");

            // Deux canons sur affût.
            foreach (float x in new[] { -11f, 11f })
            {
                float z = -22f;
                Vector3 p = new Vector3(x, sol(x, z), z);
                ConstruireCanon(p, coucheBois, coucheFer);
                batteriesCanon.Add(p + new Vector3(0f, 1.35f, 1.9f));
            }

            // Un gros mortier central.
            {
                float x = 0f, z = -25f;
                Vector3 p = new Vector3(x, sol(x, z), z);
                ConstruireMortier(p, coucheBois, coucheFer);
                batteriesMortier.Add(p + new Vector3(0f, 1.5f, 0.8f));
            }

            // Deux catapultes sur les flancs.
            foreach (float x in new[] { -22f, 22f })
            {
                float z = -26f;
                Vector3 p = new Vector3(x, sol(x, z), z);
                var bras = ConstruireCatapulte(p, coucheBois, coucheFer);
                batteriesCatapulte.Add(p + new Vector3(0f, 4.4f, 0.5f));
                brasCatapultes.Add(bras);
                reculsBras.Add(0f);
            }
        }

        public Vector3 PointDepartPour(TypeArmeSiege arme, Vector3 cible)
        {
            if (arme == TypeArmeSiege.Balles)
            {
                // Les balles partent de la batterie la plus proche ou devant la caméra.
                var cam = Camera.main;
                if (cam != null) return cam.transform.position + cam.transform.forward * 1.6f - cam.transform.up * 0.45f;
            }
            if (arme == TypeArmeSiege.Canon && batteriesCanon.Count > 0)
                return batteriesCanon[tourBatterie % batteriesCanon.Count];
            if (arme == TypeArmeSiege.ObusExplosif && batteriesMortier.Count > 0)
                return batteriesMortier[tourBatterie % batteriesMortier.Count];
            if (arme == TypeArmeSiege.Catapulte && batteriesCatapulte.Count > 0)
                return batteriesCatapulte[tourBatterie % batteriesCatapulte.Count];
            return cible + new Vector3(0f, 8f, -32f);
        }

        public void Tirer(TypeArmeSiege arme, Vector3 cible, Vector3? origineForcee = null)
        {
            if (arme == TypeArmeSiege.Barrage)
            {
                LancerBarrageSur(cible);
                return;
            }

            if (arme == TypeArmeSiege.Balles)
            {
                Vector3 dep = origineForcee ?? PointDepartPour(TypeArmeSiege.Balles, cible);
                EffetsDestruction.Instance?.EffetDepartTir(dep, (cible - dep).normalized, false);
                // Salve de 9 balles légèrement dispersées pour un criblage réaliste.
                for (int i = 0; i < 9; i++)
                {
                    Vector3 disp = cible + new Vector3(UnityEngine.Random.Range(-1.4f, 1.4f), UnityEngine.Random.Range(-0.9f, 1.1f), UnityEngine.Random.Range(-1.2f, 1.2f));
                    LancerProjectileUnique(Balles, dep + UnityEngine.Random.insideUnitSphere * 0.25f, disp);
                }
                return;
            }

            var fiche = Fiche(arme);
            int idx = tourBatterie++;
            Vector3 depart = origineForcee ?? PointDepartPour(arme, cible);
            if (arme == TypeArmeSiege.Catapulte && brasCatapultes.Count > 0)
            {
                int k = idx % brasCatapultes.Count;
                reculsBras[k] = 1f;
                EffetsDestruction.Instance?.EffetTirCatapulte(depart);
            }
            else
            {
                EffetsDestruction.Instance?.EffetDepartTir(depart, (cible - depart).normalized, true);
            }
            LancerProjectileUnique(fiche, depart, cible);
        }

        void LancerProjectileUnique(FicheProjectile f, Vector3 depart, Vector3 cible)
        {
            Vector3 v0 = Balistique.VitessePourAtteindre(depart, cible, f.vitesseTir, f.flecheArc, out _);
            var go = new GameObject("Projectile_" + f.arme);
            go.transform.SetParent(transform, false);
            var mf = go.AddComponent<MeshFilter>();
            mf.sharedMesh = f.arme == TypeArmeSiege.Canon ? meshBoulet
                : f.arme == TypeArmeSiege.ObusExplosif ? meshObus
                : f.arme == TypeArmeSiege.Catapulte ? meshRocher : meshBalle;
            var mr = go.AddComponent<MeshRenderer>();
            mr.sharedMaterial = materiauBati;

            var proj = go.AddComponent<ProjectileSiege>();
            proj.Lancer(f, depart, v0, materiauBati, couchePierre, materiauTrainee);
        }

        // Déclenche une salve coordonnée de canons, mortiers, catapultes et balles autour d'une cible.
        void LancerBarrageSur(Vector3 centre)
        {
            StartCoroutine(RoutineBarrage(centre));
        }

        System.Collections.IEnumerator RoutineBarrage(Vector3 centre)
        {
            Vector3 Alea(float rx, float rz) => centre + new Vector3(UnityEngine.Random.Range(-rx, rx), UnityEngine.Random.Range(0f, 3.5f), UnityEngine.Random.Range(-rz, rz));
            Tirer(TypeArmeSiege.Canon, Alea(5f, 4f));
            yield return new WaitForSeconds(0.16f);
            Tirer(TypeArmeSiege.Catapulte, Alea(7f, 6f));
            yield return new WaitForSeconds(0.18f);
            Tirer(TypeArmeSiege.ObusExplosif, Alea(5f, 5f));
            yield return new WaitForSeconds(0.16f);
            Tirer(TypeArmeSiege.Canon, Alea(6f, 5f));
            yield return new WaitForSeconds(0.18f);
            Tirer(TypeArmeSiege.Balles, Alea(4f, 3f), batteriesCanon.Count > 0 ? batteriesCanon[0] : (Vector3?)null);
            yield return new WaitForSeconds(0.22f);
            Tirer(TypeArmeSiege.ObusExplosif, Alea(7f, 6f));
            yield return new WaitForSeconds(0.18f);
            Tirer(TypeArmeSiege.Catapulte, Alea(8f, 7f));
        }

        // Applique physiquement une explosion à tout le décor environnant : bâtiments, débris en vol, accessoires et barils.
        public static void AppliquerExplosionGlobale(
            Vector3 centre, Vector3 normale, float rayon, float degats, float impulsion,
            float intensiteSuie, bool grosseDetonation, bool incendiaire)
        {
            if (GestionnaireDebris.Instance != null) GestionnaireDebris.Instance.TotalExplosions++;

            EffetsDestruction.Instance?.DeclencherExplosion(centre, normale, rayon, MatierePhysique.PierreMoellons.couleurPoussiere, grosseDetonation, true);

            // 1. Tous les bâtiments destructibles dans la zone d'onde de choc.
            if (GestionnaireDebris.Instance != null)
            {
                var liste = GestionnaireDebris.Instance.Structures;
                for (int i = 0; i < liste.Count; i++)
                {
                    if (liste[i] != null)
                        liste[i].SubirExplosion(centre, rayon, degats, impulsion, intensiteSuie, incendiaire);
                }
            }

            // 2. Tous les corps physiques libres, accessoires et barils de poudre (réaction en chaîne!).
            var touches = Physics.OverlapSphere(centre, rayon * 1.25f, ~0, QueryTriggerInteraction.Ignore);
            var dejaPousses = new HashSet<Rigidbody>();
            for (int i = 0; i < touches.Length; i++)
            {
                var col = touches[i];
                if (col == null) continue;
                var baril = col.GetComponentInParent<BarilDePoudre>();
                if (baril != null)
                {
                    float d = Vector3.Distance(centre, baril.transform.position);
                    if (d < rayon * 1.1f) baril.Declencher(0.05f + d * 0.015f);
                }
                var acc = col.GetComponentInParent<AccessoirePhysique>();
                if (acc != null)
                {
                    float att = Balistique.AttenuationSouffle(Vector3.Distance(centre, acc.transform.position), rayon * 1.2f);
                    if (att > 0.02f)
                    {
                        Vector3 dir = (acc.transform.position - centre + Vector3.up * 0.6f).normalized;
                        acc.SubirChoc(acc.transform.position, dir * (impulsion * 8f * att), degats * att);
                    }
                }
                var rb = col.attachedRigidbody;
                if (rb != null && !rb.isKinematic && dejaPousses.Add(rb))
                {
                    rb.AddExplosionForce(impulsion * 420f, centre, rayon * 1.35f, 1.35f, ForceMode.Impulse);
                }
            }
        }

        void Update()
        {
            // Animation de lancer et retour du bras des catapultes.
            for (int i = 0; i < brasCatapultes.Count; i++)
            {
                if (brasCatapultes[i] == null) continue;
                reculsBras[i] = Mathf.MoveTowards(reculsBras[i], 0f, Time.deltaTime * 1.4f);
                float angle = Mathf.Lerp(-38f, 48f, Mathf.SmoothStep(0f, 1f, Mathf.Sin(reculsBras[i] * Mathf.PI)));
                brasCatapultes[i].localRotation = Quaternion.Euler(angle, 0f, 0f);
            }
        }

        void ConstruireCanon(Vector3 pos, byte bois, byte fer)
        {
            var racine = new GameObject("Canon_Siege");
            racine.transform.SetParent(transform, false);
            racine.transform.position = pos;
            AjouterBlocEngin(racine.transform, "Affut", new Vector3(0, 0.55f, 0), new Vector3(1.1f, 0.45f, 2.5f), bois, new Color32(95, 72, 52, 255));
            AjouterBlocEngin(racine.transform, "RoueG", new Vector3(-0.72f, 0.55f, 0.4f), new Vector3(0.18f, 1.1f, 1.1f), bois, new Color32(82, 62, 46, 255));
            AjouterBlocEngin(racine.transform, "RoueD", new Vector3(0.72f, 0.55f, 0.4f), new Vector3(0.18f, 1.1f, 1.1f), bois, new Color32(82, 62, 46, 255));
            var fut = AjouterBlocEngin(racine.transform, "Fut", new Vector3(0, 1.18f, 0.45f), new Vector3(0.46f, 0.46f, 2.9f), fer, new Color32(52, 52, 56, 255));
            fut.transform.localRotation = Quaternion.Euler(-8f, 0f, 0f);
        }

        void ConstruireMortier(Vector3 pos, byte bois, byte fer)
        {
            var racine = new GameObject("Mortier_Siege");
            racine.transform.SetParent(transform, false);
            racine.transform.position = pos;
            AjouterBlocEngin(racine.transform, "Socle", new Vector3(0, 0.35f, 0), new Vector3(1.9f, 0.7f, 2.2f), bois, new Color32(86, 66, 48, 255));
            var tube = AjouterBlocEngin(racine.transform, "Tube", new Vector3(0, 1.15f, 0.25f), new Vector3(0.76f, 0.76f, 1.85f), fer, new Color32(46, 46, 52, 255));
            tube.transform.localRotation = Quaternion.Euler(-48f, 0f, 0f);
        }

        Transform ConstruireCatapulte(Vector3 pos, byte bois, byte fer)
        {
            var racine = new GameObject("Catapulte_Siege");
            racine.transform.SetParent(transform, false);
            racine.transform.position = pos;
            AjouterBlocEngin(racine.transform, "Chassis", new Vector3(0, 0.35f, 0), new Vector3(2.8f, 0.55f, 5.2f), bois, new Color32(98, 76, 56, 255));
            AjouterBlocEngin(racine.transform, "MontantG", new Vector3(-1.15f, 1.8f, 0.3f), new Vector3(0.35f, 3.0f, 0.42f), bois, new Color32(86, 66, 48, 255));
            AjouterBlocEngin(racine.transform, "MontantD", new Vector3(1.15f, 1.8f, 0.3f), new Vector3(0.35f, 3.0f, 0.42f), bois, new Color32(86, 66, 48, 255));
            AjouterBlocEngin(racine.transform, "Traverse", new Vector3(0, 3.05f, 0.3f), new Vector3(2.7f, 0.38f, 0.38f), bois, new Color32(86, 66, 48, 255));
            var pivot = new GameObject("BrasCatapulte").transform;
            pivot.SetParent(racine.transform, false);
            pivot.localPosition = new Vector3(0, 1.4f, 0.3f);
            AjouterBlocEngin(pivot, "Poutre", new Vector3(0, 1.6f, -0.5f), new Vector3(0.28f, 3.8f, 0.28f), bois, new Color32(110, 84, 58, 255));
            AjouterBlocEngin(pivot, "Cuiller", new Vector3(0, 3.55f, -0.75f), new Vector3(0.95f, 0.45f, 0.95f), fer, new Color32(62, 58, 52, 255));
            return pivot;
        }

        GameObject AjouterBlocEngin(Transform parent, string nom, Vector3 pos, Vector3 taille, byte couche, Color32 teinte)
        {
            var go = new GameObject(nom);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = pos;
            var mesh = DecoupeMaillage.CreerBlocIrregulier(couche, teinte, 0.5f, (uint)(nom.GetHashCode() ^ 31));
            aDetruire.Add(mesh);
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            go.AddComponent<MeshRenderer>().sharedMaterial = materiauBati;
            go.transform.localScale = taille;
            return go;
        }

        void OnDestroy()
        {
            for (int i = 0; i < aDetruire.Count; i++) if (aDetruire[i] != null) Destroy(aDetruire[i]);
            aDetruire.Clear();
        }
    }
}
