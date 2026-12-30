using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne.Destruction
{
    // Solveur pur d'intégrité structurelle : ancrages au sol, colonnes porteuses verticales,
    // liaisons latérales de cisaillement/flexion et détection des îlots isolés ou porte-à-faux en surcharge.
    // Séparé de MonoBehaviour pour être prouvé directement en tests unitaires.
    public sealed class GrapheStructurel
    {
        public const float GRAVITE = 9.81f;

        public struct Lien
        {
            public int voisin;
            public bool supportVertical; // vrai si `voisin` porte directement cette cellule par dessous
            public float capacite;       // force maximale (N) avant rupture
            public float usure;          // 0..1 : affaiblissement par les ondes de choc
        }

        public sealed class Noeud
        {
            public int index;
            public Vector3 centre;
            public Bounds bornes;
            public float masse;
            public float tenueLien;
            public float resistanceImpact;
            public float sante = 1f;
            public bool estAuSol;
            public bool intact = true;
            public readonly List<Lien> liens = new List<Lien>(8);
        }

        public struct EffondrementPrevu
        {
            public int index;
            public float delai;
            public Vector3 directionBascule;
        }

        public readonly List<Noeud> noeuds = new List<Noeud>();

        public int AjouterNoeud(Vector3 centre, Bounds bornes, float masse, float tenueLien, float resistanceImpact, bool estAuSol)
        {
            int idx = noeuds.Count;
            noeuds.Add(new Noeud
            {
                index = idx,
                centre = centre,
                bornes = bornes,
                masse = Mathf.Max(5f, masse),
                tenueLien = Mathf.Max(500f, tenueLien),
                resistanceImpact = Mathf.Max(10f, resistanceImpact),
                estAuSol = estAuSol,
            });
            return idx;
        }

        // Relie les cellules dont les volumes englobants se touchent, en distinguant support vertical et liaison latérale.
        public void ConstruireLiens(float marge = 0.30f)
        {
            for (int i = 0; i < noeuds.Count; i++) noeuds[i].liens.Clear();
            var expand = Vector3.one * (marge * 2f);

            for (int i = 0; i < noeuds.Count; i++)
            {
                var a = noeuds[i];
                var ba = new Bounds(a.bornes.center, a.bornes.size + expand);
                for (int j = i + 1; j < noeuds.Count; j++)
                {
                    var b = noeuds[j];
                    var bb = new Bounds(b.bornes.center, b.bornes.size + expand);
                    if (!ba.Intersects(bb)) continue;

                    float dy = b.centre.y - a.centre.y;
                    float dxz = Vector2.Distance(new Vector2(a.centre.x, a.centre.z), new Vector2(b.centre.x, b.centre.z));
                    bool aPorteB = dy > 0.35f && dxz < Mathf.Max(a.bornes.extents.x, b.bornes.extents.x) + Mathf.Max(a.bornes.extents.z, b.bornes.extents.z) + marge;
                    bool bPorteA = -dy > 0.35f && dxz < Mathf.Max(a.bornes.extents.x, b.bornes.extents.x) + Mathf.Max(a.bornes.extents.z, b.bornes.extents.z) + marge;

                    float tenue = Mathf.Min(a.tenueLien, b.tenueLien);
                    a.liens.Add(new Lien { voisin = j, supportVertical = bPorteA, capacite = tenue * (bPorteA ? 1.55f : 0.72f) });
                    b.liens.Add(new Lien { voisin = i, supportVertical = aPorteB, capacite = tenue * (aPorteB ? 1.55f : 0.72f) });
                }
            }
        }

        // Affaiblit les liaisons proches d'une explosion : même sans casser tout de suite, des chocs répétés ébranlent le mur.
        public void FragiliserLiens(Vector3 centreLocal, float rayon, float intensite)
        {
            float r2 = rayon * rayon;
            for (int i = 0; i < noeuds.Count; i++)
            {
                var n = noeuds[i];
                if (!n.intact) continue;
                float d2 = (n.centre - centreLocal).sqrMagnitude;
                if (d2 > r2) continue;
                float k = (1f - Mathf.Sqrt(d2) / Mathf.Max(0.1f, rayon)) * intensite;
                for (int l = 0; l < n.liens.Count; l++)
                {
                    var lien = n.liens[l];
                    lien.usure = Mathf.Clamp01(lien.usure + k * 0.45f);
                    n.liens[l] = lien;
                }
            }
        }

        // Détache une cellule et calcule tous les morceaux devenus instables (îlots coupés du sol ou porte-à-faux surchargés).
        public List<EffondrementPrevu> EvaluerEffondrement(Vector3 origineBreche)
        {
            int n = noeuds.Count;
            var resultats = new List<EffondrementPrevu>();
            if (n == 0) return resultats;

            // Boucle fixe jusqu'à équilibre : un effondrement en porte-à-faux peut déstabiliser ce qui reposait dessus.
            var tombes = new bool[n];
            var delais = new float[n];
            var bascules = new Vector3[n];
            int passe = 0;

            while (passe < 8)
            {
                passe++;
                bool changement = false;

                // 1. Support vertical direct depuis le sol (propagation de bas en haut).
                var supportDirect = new bool[n];
                var ordreY = new int[n];
                for (int i = 0; i < n; i++) ordreY[i] = i;
                Array.Sort(ordreY, (a, b) => noeuds[a].centre.y.CompareTo(noeuds[b].centre.y));

                for (int k = 0; k < n; k++)
                {
                    int i = ordreY[k];
                    var node = noeuds[i];
                    if (!node.intact || tombes[i]) continue;
                    if (node.estAuSol) { supportDirect[i] = true; continue; }
                    for (int l = 0; l < node.liens.Count; l++)
                    {
                        var lien = node.liens[l];
                        var v = noeuds[lien.voisin];
                        // Un appui trop ébranlé par les explosions ou fissuré ne tient plus une colonne porteuse.
                        if (lien.supportVertical && !tombes[lien.voisin] && v.intact && supportDirect[lien.voisin] && lien.usure < 0.78f && v.sante > 0.25f)
                        {
                            supportDirect[i] = true;
                            break;
                        }
                    }
                }

                // 2. Distance en porte-à-faux (sauts horizontaux depuis une colonne portée et saine).
                var porteAFaux = new int[n];
                for (int i = 0; i < n; i++) porteAFaux[i] = int.MaxValue;
                var file = new Queue<int>();
                for (int i = 0; i < n; i++)
                {
                    if (supportDirect[i] && noeuds[i].sante > 0.25f) { porteAFaux[i] = 0; file.Enqueue(i); }
                }
                while (file.Count > 0)
                {
                    int u = file.Dequeue();
                    int distSuiv = porteAFaux[u] + 1;
                    var nu = noeuds[u];
                    for (int l = 0; l < nu.liens.Count; l++)
                    {
                        var lien = nu.liens[l];
                        int v = lien.voisin;
                        if (tombes[v] || !noeuds[v].intact || lien.usure >= 0.78f) continue;
                        if (distSuiv < porteAFaux[v])
                        {
                            porteAFaux[v] = distSuiv;
                            file.Enqueue(v);
                        }
                    }
                }

                // 3. Masse cumulée suspendue au-dessus de chaque cellule en porte-à-faux (de haut en bas).
                var massePortee = new float[n];
                for (int k = n - 1; k >= 0; k--)
                {
                    int i = ordreY[k];
                    if (!noeuds[i].intact || tombes[i]) continue;
                    massePortee[i] += noeuds[i].masse;
                    if (!supportDirect[i])
                    {
                        // Transfère la masse vers les appuis verticaux en dessous s'il en existe.
                        int nbBas = 0;
                        for (int l = 0; l < noeuds[i].liens.Count; l++)
                            if (noeuds[i].liens[l].supportVertical && noeuds[noeuds[i].liens[l].voisin].intact && !tombes[noeuds[i].liens[l].voisin]) nbBas++;
                        if (nbBas > 0)
                        {
                            float part = massePortee[i] / nbBas;
                            for (int l = 0; l < noeuds[i].liens.Count; l++)
                                if (noeuds[i].liens[l].supportVertical && noeuds[noeuds[i].liens[l].voisin].intact && !tombes[noeuds[i].liens[l].voisin])
                                    massePortee[noeuds[i].liens[l].voisin] += part;
                        }
                    }
                }

                // 4. Décision de rupture : îlot isolé (infini), porte-à-faux trop long (>= 2), ou surcharge en cisaillement.
                for (int i = 0; i < n; i++)
                {
                    var node = noeuds[i];
                    if (!node.intact || tombes[i] || supportDirect[i]) continue;

                    bool casse = porteAFaux[i] >= 2;
                    Vector3 versAppui = Vector3.zero;
                    if (!casse)
                    {
                        float capaciteRestante = 0f;
                        for (int l = 0; l < node.liens.Count; l++)
                        {
                            var lien = node.liens[l];
                            int v = lien.voisin;
                            if (tombes[v] || !noeuds[v].intact) continue;
                            if (porteAFaux[v] < porteAFaux[i])
                            {
                                float santeLien = Mathf.Min(node.sante, noeuds[v].sante);
                                capaciteRestante += lien.capacite * (1f - lien.usure) * (0.40f + 0.60f * santeLien);
                                versAppui += (noeuds[v].centre - node.centre);
                            }
                        }
                        float effort = massePortee[i] * GRAVITE * 1.45f;
                        if (effort > capaciteRestante * 0.85f) casse = true;
                    }

                    if (casse)
                    {
                        tombes[i] = true;
                        changement = true;
                        float distBreche = Vector3.Distance(node.centre, origineBreche);
                        delais[i] = Mathf.Clamp(0.03f + distBreche * 0.018f + (passe - 1) * 0.045f, 0.02f, 0.34f);

                        // Direction naturelle de bascule : s'éloigne de l'appui restant et penche vers la brèche.
                        Vector3 dir = versAppui.sqrMagnitude > 1e-4f
                            ? (-versAppui.normalized * 0.7f + (origineBreche - node.centre).normalized * 0.3f)
                            : (origineBreche - node.centre);
                        dir.y = 0f;
                        if (dir.sqrMagnitude < 1e-4f) dir = new Vector3(1f, 0f, 0f);
                        bascules[i] = dir.normalized;
                    }
                }

                if (!changement) break;
            }

            for (int i = 0; i < n; i++)
            {
                if (!tombes[i]) continue;
                noeuds[i].intact = false;
                resultats.Add(new EffondrementPrevu { index = i, delai = delais[i], directionBascule = bascules[i] });
            }
            return resultats;
        }
    }

    // Composant de destruction complète posé sur chaque bâtiment (maison, muraille, tour, donjon, porte, chapelle, halle, grenier).
    // Intact : 1 appel de dessin avec le maillage complet. Dès le premier impact : bascule transparente sur les cellules
    // découpées, brèches locales, sous-fracture dynamique à l'impact, marques de balles et effondrement gravitaire en cascade.
    public sealed class StructureDestructible : MonoBehaviour
    {
        static readonly int MONTEE = Shader.PropertyToID("_Montee");
        static readonly int FEU = Shader.PropertyToID("_Feu");

        public sealed class Cellule
        {
            public int index;
            public MaillageEditable maillage;
            public Mesh meshUnity;
            public GameObject objet;
            public MeshRenderer rendu;
            public Collider collider;
            public ProprietesMatiere matiere;
            public byte coucheInterieure;
            public Color32 teinteInterieure;
            public Vector3 centreLocal;
            public Bounds bornesLocales;
            public float masse;
            public float noircissement;
            public float braise;
            public bool detachee;
            public bool effondrementProgramme;
            public float compteARebours;
            public Vector3 directionBascule;
        }

        public string nomBatiment;
        public string categorie; // Maison, Muraille, Tour, Donjon, Porte, Chapelle, Halle, Commun, Clôture
        public bool estBrule;

        GrapheStructurel graphe;
        readonly List<Cellule> cellules = new List<Cellule>(48);
        readonly List<Mesh> maillagesDetruire = new List<Mesh>(64);
        GameObject visuelIntact;
        Material materiauCellules;
        MaterialPropertyBlock bloc;
        Transform conteneurDebris;
        bool fractureActivee;
        int nbCellulesIntactes;
        Brasier incendie;
        float intensiteFeu;
        float solBatiment;

        public int NombreCellules => cellules.Count;
        public int NombreIntactes => nbCellulesIntactes;
        public float RatioIntact => cellules.Count == 0 ? 0f : (float)nbCellulesIntactes / cellules.Count;
        public GrapheStructurel Graphe => graphe;

        public void Initialiser(
            KitCharge kit,
            MaisonComposee maison,
            float4 sol,
            Material materiauIntact,
            Material materiauDestructible,
            Transform racineDebris,
            string nom,
            string type,
            float tailleCellule,
            uint graine,
            int maxCellules = 44)
        {
            nomBatiment = nom;
            categorie = type;
            materiauCellules = materiauDestructible;
            conteneurDebris = racineDebris;
            solBatiment = transform.position.y;
            bloc = new MaterialPropertyBlock();

            // 1. Construire le maillage éditable LOD 1 (net, fermé, optimal pour la découpe 3D en temps réel).
            var complet = DecoupeMaillage.ExtraireDuKit(kit, maison, 1, sol);
            if (complet.EstVide) complet = DecoupeMaillage.ExtraireDuKit(kit, maison, 0, sol);
            var bornesGlobales = complet.CalculerBornes();
            float seuilSol = Mathf.Max(bornesGlobales.min.y, -0.3f) + 0.85f;

            // 2. Visuel intact unique (1 seul draw call tant que le bâtiment n'est pas touché).
            var meshIntact = complet.VersMesh(nom + "_Intact");
            maillagesDetruire.Add(meshIntact);
            visuelIntact = new GameObject("Intact");
            visuelIntact.transform.SetParent(transform, false);
            visuelIntact.AddComponent<MeshFilter>().sharedMesh = meshIntact;
            var rIntact = visuelIntact.AddComponent<MeshRenderer>();
            rIntact.sharedMaterial = materiauIntact;
            rIntact.lightProbeUsage = LightProbeUsage.Off;

            // 3. Partitionner en cellules structurelles cohérentes et bâtir le graphe d'intégrité.
            var parts = DecoupeMaillage.PartitionnerEnCellules(complet, kit.Matieres, tailleCellule, graine, maxCellules);
            graphe = new GrapheStructurel();
            cellules.Clear();

            for (int i = 0; i < parts.Count; i++)
            {
                var part = parts[i];
                var b = part.CalculerBornes();
                byte coucheDom = part.CoucheDominante();
                var prop = MatierePhysique.PourCouche(kit.Matieres, coucheDom);
                byte coucheIn = MatierePhysique.CoucheInterieure(kit.Matieres, prop);
                var teinteIn = coucheIn < maison.teintes.Length ? maison.teintes[coucheIn] : new Color32(178, 174, 166, 255);
                float masse = DecoupeMaillage.EstimerMasse(part, prop);
                bool auSol = b.min.y <= seuilSol;

                var meshCell = part.VersMesh(nom + "_C" + i);
                maillagesDetruire.Add(meshCell);

                var go = new GameObject("Cellule_" + i);
                go.transform.SetParent(transform, false);
                go.AddComponent<MeshFilter>().sharedMesh = meshCell;
                var mr = go.AddComponent<MeshRenderer>();
                mr.sharedMaterial = materiauCellules;
                mr.lightProbeUsage = LightProbeUsage.Off;
                mr.enabled = false; // invisible tant que le bâtiment est intact

                var bc = go.AddComponent<BoxCollider>();
                bc.center = b.center;
                bc.size = Vector3.Max(b.size, new Vector3(0.28f, 0.28f, 0.28f));
                bc.sharedMaterial = MatierePhysique.MaterielPhysique(prop);

                var jeton = go.AddComponent<CelluleReceptrice>();
                jeton.structure = this;
                jeton.indexCellule = i;

                int idx = graphe.AjouterNoeud(b.center, b, masse, prop.tenueLien, prop.resistanceImpact, auSol);
                cellules.Add(new Cellule
                {
                    index = idx,
                    maillage = part,
                    meshUnity = meshCell,
                    objet = go,
                    rendu = mr,
                    collider = bc,
                    matiere = prop,
                    coucheInterieure = coucheIn,
                    teinteInterieure = teinteIn,
                    centreLocal = b.center,
                    bornesLocales = b,
                    masse = masse,
                });
            }

            // Sécurité : si aucune cellule ne touche le seuil (terrain en pente), ancrer la tranche la plus basse.
            bool unAuSol = false;
            for (int i = 0; i < graphe.noeuds.Count; i++) if (graphe.noeuds[i].estAuSol) { unAuSol = true; break; }
            if (!unAuSol && graphe.noeuds.Count > 0)
            {
                float minY = float.MaxValue;
                for (int i = 0; i < graphe.noeuds.Count; i++) minY = Mathf.Min(minY, graphe.noeuds[i].bornes.min.y);
                for (int i = 0; i < graphe.noeuds.Count; i++)
                    if (graphe.noeuds[i].bornes.min.y <= minY + 1.2f) graphe.noeuds[i].estAuSol = true;
            }

            graphe.ConstruireLiens(0.34f);
            nbCellulesIntactes = cellules.Count;
            GestionnaireDebris.Instance?.InscrireStructure(this);
        }

        void ActiverFractureVisuelle()
        {
            if (fractureActivee) return;
            fractureActivee = true;
            if (visuelIntact != null) visuelIntact.SetActive(false);
            for (int i = 0; i < cellules.Count; i++)
            {
                var c = cellules[i];
                if (!c.detachee && c.rendu != null)
                {
                    c.rendu.enabled = true;
                    AppliquerEtatCellule(c);
                }
            }
        }

        void AppliquerEtatCellule(Cellule c)
        {
            if (c.rendu == null || bloc == null) return;
            bloc.SetVector(MONTEE, new Vector4(100000f, 100000f, 100000f, 0f));
            bloc.SetVector(FEU, new Vector4(0f, c.noircissement, c.braise, 0f));
            c.rendu.SetPropertyBlock(bloc);
        }

        // Impact direct d'un projectile (balle, boulet, rocher, obus) sur une cellule précise.
        // Retourne vrai si la cellule a cédé (utile pour la sur-pénétration d'un boulet de canon).
        public bool SubirImpactDirect(
            int indexCellule,
            Vector3 pointMonde,
            Vector3 normaleMonde,
            Vector3 vitesseProjectile,
            float energieDegats,
            float impulsion,
            float suie,
            int nbSousMorceaux,
            bool laisserMarqueBalle,
            float rayonMarque)
        {
            if (indexCellule < 0 || indexCellule >= cellules.Count) return false;
            var c = cellules[indexCellule];
            if (c.detachee) return false;

            var noeud = graphe.noeuds[indexCellule];
            ActiverFractureVisuelle();

            c.noircissement = Mathf.Clamp01(c.noircissement + suie);
            if (suie > 0.35f) c.braise = Mathf.Clamp01(c.braise + suie * 0.7f);
            AppliquerEtatCellule(c);

            float ratioDegats = energieDegats / Mathf.Max(15f, noeud.resistanceImpact);
            noeud.sante -= ratioDegats;

            if (noeud.sante > 0f)
            {
                // Pas encore brisée : marque d'impact persistante collée sur la cellule + éclats arrachés.
                if (laisserMarqueBalle)
                    EffetsDestruction.Instance?.PoserMarqueImpact(pointMonde, normaleMonde, rayonMarque, c.objet.transform, c.matiere.couleurPoussiere);
                EffetsDestruction.Instance?.EmettreEclatsImpact(pointMonde, normaleMonde, c.matiere, c.coucheInterieure, c.teinteInterieure, materiauCellules, Mathf.Clamp((int)(ratioDegats * 8f) + 2, 2, 6));
                graphe.FragiliserLiens(transform.InverseTransformPoint(pointMonde), 2.5f, ratioDegats * 0.5f);
                return false;
            }

            // Rupture : détache la cellule en morceaux dynamiques et recalcule l'équilibre du bâtiment.
            Vector3 impactLocal = transform.InverseTransformPoint(pointMonde);
            DetacherCellule(c, pointMonde, vitesseProjectile.normalized * impulsion, nbSousMorceaux, suie > 0.3f ? 0.85f : 0.15f);
            EvaluerEffondrementsEnCascade(impactLocal);
            return true;
        }

        // Onde de choc sphérique d'une explosion : endommage, noircit, arrache les cellules dans le rayon et secoue les liaisons.
        public void SubirExplosion(Vector3 centreMonde, float rayon, float puissanceDegats, float impulsionMax, float intensiteSuie, bool incendiaire)
        {
            if (nbCellulesIntactes == 0) return;
            Vector3 centreLocal = transform.InverseTransformPoint(centreMonde);
            float rayonLocal = rayon / Mathf.Max(0.25f, transform.lossyScale.x);

            // Rejet rapide hors portée.
            bool dansPortee = false;
            for (int i = 0; i < cellules.Count; i++)
            {
                if (cellules[i].detachee) continue;
                Vector3 posMonde = transform.TransformPoint(cellules[i].centreLocal);
                if (Vector3.Distance(posMonde, centreMonde) <= rayon + cellules[i].bornesLocales.extents.magnitude)
                {
                    dansPortee = true;
                    break;
                }
            }
            if (!dansPortee) return;

            ActiverFractureVisuelle();
            graphe.FragiliserLiens(centreLocal, rayonLocal * 1.35f, 0.85f);

            bool uneDetachee = false;
            for (int i = 0; i < cellules.Count; i++)
            {
                var c = cellules[i];
                if (c.detachee) continue;
                Vector3 posMonde = transform.TransformPoint(c.centreLocal);
                float d = Mathf.Max(0.35f, Vector3.Distance(posMonde, centreMonde) - c.bornesLocales.extents.magnitude * 0.5f);
                if (d > rayon) continue;

                float facteur = 1f - (d / rayon);
                float attenuation = facteur * facteur; // décroissance réaliste de surpression
                c.noircissement = Mathf.Clamp01(c.noircissement + intensiteSuie * Mathf.Pow(facteur, 0.7f));
                if (incendiaire) c.braise = Mathf.Clamp01(c.braise + facteur * 0.85f);
                AppliquerEtatCellule(c);

                var noeud = graphe.noeuds[i];
                noeud.sante -= (puissanceDegats * attenuation) / Mathf.Max(15f, noeud.resistanceImpact);
                if (noeud.sante <= 0f)
                {
                    Vector3 dirSouffle = (posMonde - centreMonde).normalized;
                    dirSouffle.y = Mathf.Max(0.18f, dirSouffle.y + 0.35f);
                    dirSouffle.Normalize();
                    int sous = facteur > 0.55f ? 4 : 2;
                    DetacherCellule(c, centreMonde, dirSouffle * (impulsionMax * attenuation), sous, incendiaire ? 0.9f : 0.35f);
                    uneDetachee = true;
                }
            }

            // Limite les brasiers actifs simultanés pour garder une fumée lisible qui laisse voir les ruines.
            if (incendiaire && !estBrule && UnityEngine.Random.value < 0.45f && CompterBrasiersActifs() < 3)
                AllumerBrasier(centreMonde);

            if (uneDetachee)
                EvaluerEffondrementsEnCascade(centreLocal);
        }

        // Écrasement par un bloc tombant d'un autre bâtiment ou d'une tour.
        public void SubirEcrasement(Vector3 pointMonde, Vector3 vitesseImpact, float masseBloc)
        {
            if (nbCellulesIntactes == 0) return;
            float energie = 0.5f * masseBloc * vitesseImpact.sqrMagnitude;
            float degats = energie * 0.012f;
            if (degats < 18f) return;

            int proche = -1;
            float bestD = 3.2f;
            for (int i = 0; i < cellules.Count; i++)
            {
                if (cellules[i].detachee) continue;
                float d = Vector3.Distance(transform.TransformPoint(cellules[i].centreLocal), pointMonde);
                if (d < bestD) { bestD = d; proche = i; }
            }
            if (proche >= 0)
            {
                SubirImpactDirect(proche, pointMonde, Vector3.up, vitesseImpact, degats, vitesseImpact.magnitude * 0.65f, 0.08f, 2, false, 0.5f);
            }
        }

        void EvaluerEffondrementsEnCascade(Vector3 origineBrecheLocal)
        {
            var prevus = graphe.EvaluerEffondrement(origineBrecheLocal);
            for (int i = 0; i < prevus.Count; i++)
            {
                var p = prevus[i];
                var c = cellules[p.index];
                if (c.detachee || c.effondrementProgramme) continue;
                c.effondrementProgramme = true;
                c.compteARebours = p.delai;
                c.directionBascule = transform.TransformDirection(p.directionBascule);
            }
            if (prevus.Count > 0 && GestionnaireDebris.Instance != null)
                GestionnaireDebris.Instance.TotalEffondrements++;
        }

        void DetacherCellule(Cellule c, Vector3 pointImpactMonde, Vector3 impulsionVecteur, int nbSousMorceaux, float chaleur)
        {
            if (c.detachee) return;
            c.detachee = true;
            graphe.noeuds[c.index].intact = false;
            nbCellulesIntactes = Mathf.Max(0, nbCellulesIntactes - 1);
            if (GestionnaireDebris.Instance != null) GestionnaireDebris.Instance.TotalFractures++;

            // Désactive l'objet entier de la cellule statique (emporte les marques de balles collées dessus : zéro flotteur).
            if (c.objet != null) c.objet.SetActive(false);

            Vector3 impactLocal = transform.InverseTransformPoint(pointImpactMonde);
            int cibleMorceaux = GestionnaireDebris.Instance != null && GestionnaireDebris.Instance.PeutSousFracturer()
                ? Mathf.Clamp(nbSousMorceaux, 1, 5) : 1;

            uint graine = (uint)(c.index * 2654435761u ^ (uint)Mathf.Abs(transform.position.x * 131f + transform.position.z * 977f) + 19u);
            var morceaux = cibleMorceaux > 1
                ? DecoupeMaillage.SubFracturer(c.maillage, impactLocal, cibleMorceaux, c.coucheInterieure, c.teinteInterieure, c.matiere.epaisseurTranche, graine)
                : new List<MaillageEditable> { c.maillage.Cloner() };

            var hasard = new Unity.Mathematics.Random(math.max(1u, graine));
            Vector3 centreCellMonde = transform.TransformPoint(c.centreLocal);
            EffetsDestruction.Instance?.EmettrePoussiereChoc(centreCellMonde, Vector3.up, c.matiere.couleurPoussiere, 0.75f);

            for (int i = 0; i < morceaux.Count; i++)
            {
                var m = morceaux[i];
                if (m.EstVide || m.NombreTriangles < 4) continue;
                DecoupeMaillage.SolidifierMorceau(m, c.matiere.epaisseurTranche * 0.85f, c.coucheInterieure, c.teinteInterieure);
                float3 centroide = m.CalculerCentroide(out _);
                m.Translater(-centroide);

                var mesh = m.VersMesh(nomBatiment + "_D" + c.index + "_" + i);
                GestionnaireDebris.Instance?.SuivreMaillage(mesh);

                Vector3 posMonde = transform.TransformPoint((Vector3)centroide);
                Vector3 depuisImpact = posMonde - pointImpactMonde;
                if (depuisImpact.sqrMagnitude < 1e-4f)
                    depuisImpact = new Vector3(hasard.NextFloat(-1, 1), 0.35f, hasard.NextFloat(-1, 1));
                depuisImpact.Normalize();

                var go = new GameObject(nomBatiment + "_Debris_" + c.index + "_" + i);
                go.transform.SetParent(conteneurDebris, false);
                go.transform.SetPositionAndRotation(posMonde + depuisImpact * 0.025f, transform.rotation);
                go.transform.localScale = transform.lossyScale;

                float masseMorceau = Mathf.Max(10f, DecoupeMaillage.EstimerMasse(m, c.matiere));
                float vitesseBase = impulsionVecteur.magnitude / Mathf.Pow(masseMorceau, 0.35f);
                Vector3 vInit = impulsionVecteur.normalized * Mathf.Clamp(vitesseBase, 0.4f, 24f) * hasard.NextFloat(0.75f, 1.32f)
                    + depuisImpact * hasard.NextFloat(0.6f, 2.6f)
                    + Vector3.up * hasard.NextFloat(0.2f, 1.8f);

                // Couple de rotation réaliste issu du bras de levier entre impact et centre de masse du bloc.
                Vector3 bras = posMonde - pointImpactMonde;
                Vector3 couple = Vector3.Cross(bras.normalized, vInit) * 0.45f;
                Vector3 wInit = Vector3.ClampMagnitude(couple + new Vector3(hasard.NextFloat(-3.5f, 3.5f), hasard.NextFloat(-3.5f, 3.5f), hasard.NextFloat(-3.5f, 3.5f)), 9f);

                var debris = go.AddComponent<DebrisPhysique>();
                debris.Initialiser(
                    cibleMorceaux <= 2 ? m : null,
                    mesh, c.matiere, c.coucheInterieure, c.teinteInterieure, materiauCellules,
                    masseMorceau, 0, c.noircissement, Mathf.Max(c.braise, chaleur), vInit, wInit);
            }
        }

        void AllumerBrasier(Vector3 ouMonde)
        {
            var ville = FindFirstObjectByType<VilleDeMontagne>();
            if (ville == null || ville.reglages == null || ville.reglages.shaderBrasier == null) return;
            estBrule = true;
            intensiteFeu = 1f;
            var foyers = new List<Vector3>
            {
                ouMonde + Vector3.up * 0.3f,
                ouMonde + new Vector3(1.1f, 0.4f, -0.7f),
                ouMonde + new Vector3(-0.9f, 0.5f, 0.9f),
            };
            var panaches = new List<Vector3> { ouMonde + Vector3.up * 1.4f };
            var eclats = new List<Vector3> { ouMonde + Vector3.up * 1.8f };
            incendie?.Dispose();
            incendie = new Brasier(ville.reglages, transform, foyers, panaches, eclats, solBatiment + 0.3f);
        }

        void Update()
        {
            float dt = Time.deltaTime;

            // Déclenche les effondrements gravitaires programmés avec un léger décalage en cascade réaliste.
            for (int i = 0; i < cellules.Count; i++)
            {
                var c = cellules[i];
                if (!c.effondrementProgramme || c.detachee) continue;
                c.compteARebours -= dt;
                if (c.compteARebours <= 0f)
                {
                    c.effondrementProgramme = false;
                    Vector3 centreMonde = transform.TransformPoint(c.centreLocal);
                    // Bascule gravitaire vers la brèche : faible vitesse initiale, la gravité et la rotation font le spectacle.
                    Vector3 pousseeBascule = c.directionBascule * 2.4f + Vector3.down * 0.9f;
                    DetacherCellule(c, centreMonde - c.directionBascule * 1.4f, pousseeBascule, 2, c.braise);
                    EffetsDestruction.Instance?.JouerSonChoc(centreMonde, c.matiere.famille, 0.65f);
                }
            }

            if (incendie != null)
            {
                intensiteFeu = Mathf.Max(0.22f, intensiteFeu - dt * 0.025f);
                // Fumée modérée pour que les flammes et les gravats restent parfaitement visibles.
                incendie.Dessiner(intensiteFeu * 0.78f, 0.36f, 0.48f, 1f - RatioIntact);
            }
        }

        static int CompterBrasiersActifs()
        {
            if (GestionnaireDebris.Instance == null) return 0;
            int n = 0;
            var liste = GestionnaireDebris.Instance.Structures;
            for (int i = 0; i < liste.Count; i++) if (liste[i] != null && liste[i].estBrule) n++;
            return n;
        }

        void OnDestroy()
        {
            incendie?.Dispose();
            incendie = null;
            GestionnaireDebris.Instance?.DesinscrireStructure(this);
            for (int i = 0; i < maillagesDetruire.Count; i++)
                if (maillagesDetruire[i] != null) Destroy(maillagesDetruire[i]);
            maillagesDetruire.Clear();
        }
    }

    // Relais léger posé sur le collider de chaque cellule statique pour identifier immédiatement quelle cellule est frappée.
    public sealed class CelluleReceptrice : MonoBehaviour
    {
        public StructureDestructible structure;
        public int indexCellule;
    }

    // Baril de poudre explosif destructible : explose en réaction en chaîne au moindre tir, choc ou souffle voisin.
    public sealed class BarilDePoudre : MonoBehaviour
    {
        public float rayonExplosion = 6.8f;
        public float degats = 230f;
        public float impulsion = 32f;

        bool arme;
        float delai;

        public void Declencher(float attente = 0.06f)
        {
            if (arme) return;
            arme = true;
            delai = Mathf.Max(0.01f, attente);
        }

        void Update()
        {
            if (!arme) return;
            delai -= Time.deltaTime;
            if (delai <= 0f)
            {
                Vector3 pos = transform.position + Vector3.up * 0.45f;
                Destroy(gameObject);
                ArsenalSiege.AppliquerExplosionGlobale(pos, Vector3.up, rayonExplosion, degats, impulsion, 0.95f, true, true);
            }
        }
    }

    // Accessoire physique du décor (charrette, tonneau, caisse, banc, tas de bûches) qui s'éveille à l'impact et éclate en bois.
    public sealed class AccessoirePhysique : MonoBehaviour
    {
        public float sante = 35f;
        public byte coucheBois;
        public Color32 teinteBois = new Color32(110, 86, 62, 255);
        public Material materiauBati;
        Rigidbody corps;
        bool casse;

        public void Preparer(float masse, Material mat, byte couche)
        {
            materiauBati = mat;
            coucheBois = couche;
            corps = gameObject.AddComponent<Rigidbody>();
            corps.mass = masse;
            corps.linearDamping = 0.12f;
            corps.angularDamping = 0.25f;
            corps.Sleep();
        }

        public void SubirChoc(Vector3 point, Vector3 impulsion, float degats)
        {
            if (casse) return;
            if (corps != null)
            {
                corps.WakeUp();
                corps.AddForceAtPosition(impulsion, point, ForceMode.Impulse);
            }
            sante -= degats;
            if (sante <= 0f)
            {
                casse = true;
                EffetsDestruction.Instance?.EmettreEclatsImpact(transform.position + Vector3.up * 0.4f, Vector3.up, MatierePhysique.BoisCharpente, coucheBois, teinteBois, materiauBati, 7);
                EffetsDestruction.Instance?.JouerSonChoc(transform.position, FamilleMatiere.Bois, 0.65f);
                Destroy(gameObject);
            }
        }
    }
}
