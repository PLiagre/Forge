using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne.Destruction
{
    // Maillage de bâtiment en mémoire vive au format exact de `SommetDuBati`, prêt pour la découpe
    // par plans 3D, l'épaississement des tranches fracturées et la conversion en `UnityEngine.Mesh`.
    public sealed class MaillageEditable
    {
        public readonly List<SommetDuBati> sommets;
        public readonly List<int> triangles;

        public MaillageEditable(int capaciteSommets = 256, int capaciteTriangles = 512)
        {
            sommets = new List<SommetDuBati>(capaciteSommets);
            triangles = new List<int>(capaciteTriangles);
        }

        public bool EstVide => triangles.Count < 3 || sommets.Count < 3;
        public int NombreTriangles => triangles.Count / 3;

        public Bounds CalculerBornes()
        {
            if (sommets.Count == 0) return new Bounds(Vector3.zero, Vector3.zero);
            float3 bas = new float3(float.MaxValue), haut = new float3(float.MinValue);
            for (int i = 0; i < sommets.Count; i++)
            {
                float3 p = sommets[i].position;
                bas = math.min(bas, p);
                haut = math.max(haut, p);
            }
            var b = new Bounds();
            b.SetMinMax(bas, haut);
            return b;
        }

        // Centre de gravité pondéré par l'aire des triangles : évite qu'une concentration locale de
        // sommets décale le pivot de rotation d'un bloc fracturé.
        public float3 CalculerCentroide(out float aireTotale)
        {
            double3 somme = 0;
            double aire = 0;
            for (int i = 0; i + 2 < triangles.Count; i += 3)
            {
                float3 a = sommets[triangles[i]].position;
                float3 b = sommets[triangles[i + 1]].position;
                float3 c = sommets[triangles[i + 2]].position;
                double w = 0.5 * math.length(math.cross(b - a, c - a));
                if (w < 1e-8) continue;
                somme += (double3)((a + b + c) / 3f) * w;
                aire += w;
            }
            aireTotale = (float)aire;
            if (aire > 1e-6) return (float3)(somme / aire);
            if (sommets.Count == 0) return float3.zero;
            var bnd = CalculerBornes();
            return (float3)bnd.center;
        }

        // Couche de matière majoritaire (pondérée par l'aire), pour déterminer densité et résistance.
        public byte CoucheDominante()
        {
            var aires = new float[MatieresDeMontagne.COUCHES_MAX];
            for (int i = 0; i + 2 < triangles.Count; i += 3)
            {
                int i0 = triangles[i], i1 = triangles[i + 1], i2 = triangles[i + 2];
                float3 a = sommets[i0].position, b = sommets[i1].position, c = sommets[i2].position;
                float w = 0.5f * math.length(math.cross(b - a, c - a));
                byte couche = sommets[i0].etat.r;
                if (couche < aires.Length) aires[couche] += w;
            }
            byte mieux = 0;
            float max = -1f;
            for (int i = 0; i < aires.Length; i++)
                if (aires[i] > max) { max = aires[i]; mieux = (byte)i; }
            return mieux;
        }

        public void Translater(float3 decalage)
        {
            for (int i = 0; i < sommets.Count; i++)
            {
                var s = sommets[i];
                s.position += decalage;
                sommets[i] = s;
            }
        }

        public MaillageEditable Cloner()
        {
            var copie = new MaillageEditable(sommets.Count, triangles.Count);
            copie.sommets.AddRange(sommets);
            copie.triangles.AddRange(triangles);
            return copie;
        }

        public Mesh VersMesh(string nom)
        {
            var mesh = new Mesh { name = nom, indexFormat = IndexFormat.UInt32 };
            if (EstVide) return mesh;
            var donnees = Mesh.AllocateWritableMeshData(1);
            var d = donnees[0];
            d.SetVertexBufferParams(sommets.Count, SommetDuBati.Disposition);
            d.SetIndexBufferParams(triangles.Count, IndexFormat.UInt32);
            var dstV = d.GetVertexData<SommetDuBati>();
            var dstI = d.GetIndexData<uint>();
            for (int i = 0; i < sommets.Count; i++) dstV[i] = sommets[i];
            for (int i = 0; i < triangles.Count; i++) dstI[i] = (uint)triangles[i];
            const MeshUpdateFlags SANS = MeshUpdateFlags.DontRecalculateBounds | MeshUpdateFlags.DontValidateIndices;
            d.subMeshCount = 1;
            d.SetSubMesh(0, new SubMeshDescriptor(0, triangles.Count), SANS);
            Mesh.ApplyAndDisposeWritableMeshData(donnees, mesh, SANS);
            mesh.bounds = CalculerBornes();
            return mesh;
        }
    }

    // Découpe 3D réelle de tout maillage `SommetDuBati` par plans de fracture, avec préservation exacte
    // des UVs/matières extérieures, génération des tranches intérieures (pierre/bois) et solidification
    // volumétrique des morceaux détachés pour des collisions PhysX réalistes.
    public static class DecoupeMaillage
    {
        const float EPSILON_PLAN = 1e-4f;

        public static float3 LireNormale(uint n)
        {
            sbyte x = (sbyte)(n & 255);
            sbyte y = (sbyte)((n >> 8) & 255);
            sbyte z = (sbyte)((n >> 16) & 255);
            return math.normalizesafe(new float3(x, y, z) / 127f, new float3(0, 1, 0));
        }

        public static uint EcrireNormale(float3 n)
        {
            n = math.normalizesafe(n, new float3(0, 1, 0));
            int3 nn = (int3)math.round(n * 127f);
            return (uint)(nn.x & 255) | ((uint)(nn.y & 255) << 8) | ((uint)(nn.z & 255) << 16);
        }

        // Construit le maillage éditable complet d'un bâtiment (`MaisonComposee`) à partir du kit chargé.
        public static MaillageEditable ExtraireDuKit(KitCharge kit, MaisonComposee m, int niveau, float4 sol)
        {
            if (kit == null) throw new ArgumentNullException(nameof(kit));
            if (m == null) throw new ArgumentNullException(nameof(m));
            uint glissantes = Assemblage.MasqueDesGlissantes(kit.Matieres);
            var resultat = new MaillageEditable(2048, 4096);
            int baseSommet = 0;

            for (int i = 0; i < m.poses.Count; i++)
            {
                Pose p = m.poses[i];
                var t = kit.Lire(p.piece, math.min(niveau + p.recul, KitDeMontagne.NIVEAUX - 1));
                if (t.sommets == 0 || t.indices == 0) continue;
                math.sincos(p.angle, out float si, out float co);
                bool miroir = p.echelle.x * p.echelle.y * p.echelle.z < 0;
                float3 inverse = new float3(
                    math.abs(p.echelle.x) > 1e-5f ? 1f / p.echelle.x : 1f,
                    math.abs(p.echelle.y) > 1e-5f ? 1f / p.echelle.y : 1f,
                    math.abs(p.echelle.z) > 1e-5f ? 1f / p.echelle.z : 1f);

                for (int v = 0; v < t.sommets; v++)
                {
                    int k = t.sommet + v;
                    float3 a = kit.positions[k] * p.echelle;
                    float3 n = kit.normales[k] * inverse;
                    a.y += a.x * p.pente;
                    n.x -= n.y * p.pente;
                    a = new float3(a.x * co + a.z * si, a.y, -a.x * si + a.z * co) + p.ou;
                    n = math.normalizesafe(new float3(n.x * co + n.z * si, n.y, -n.x * si + n.z * co), new float3(0, 1, 0));
                    float2 e = math.saturate((a.xz - m.emprise.xy) / math.max(0.01f, m.emprise.zw - m.emprise.xy));
                    float terrain = math.lerp(math.lerp(sol.x, sol.y, e.x), math.lerp(sol.z, sol.w, e.x), e.y);
                    float hauteur = p.mural != 0 ? 1f : math.saturate((a.y - terrain) / Assemblage.HAUTEUR_NOTEE);
                    a = m.gauchissement.Tordre(a);
                    byte couche = kit.couches[k];
                    Color32 etat = kit.etats[k];
                    Color32 teinte = m.teintes[couche];
                    teinte.a = etat.r;
                    resultat.sommets.Add(new SommetDuBati
                    {
                        position = a,
                        normale = EcrireNormale(n),
                        teinte = teinte,
                        uv = kit.uvs[k] + (((glissantes >> couche) & 1u) != 0 ? p.glisse : float2.zero),
                        etat = new Color32(couche, etat.g, etat.b, etat.a),
                        lieu = new Color32((byte)math.round(hauteur * 255f), m.hasard, 0, 0),
                    });
                }

                for (int v = 0; v + 2 < t.indices; v += 3)
                {
                    int k = t.triangle + v;
                    resultat.triangles.Add(kit.indices[k] + baseSommet);
                    resultat.triangles.Add(kit.indices[miroir ? k + 2 : k + 1] + baseSommet);
                    resultat.triangles.Add(kit.indices[miroir ? k + 1 : k + 2] + baseSommet);
                }
                baseSommet += t.sommets;
            }
            return resultat;
        }

        // Coupe un maillage par le plan (n · p - d = 0). Les sommets >= 0 vont dans `devant`,
        // les sommets < 0 dans `derriere`. Ajoute un rebord de tranche texturé le long de la cassure.
        public static void CouperParPlan(
            MaillageEditable source,
            float3 normalePlan,
            float distancePlan,
            byte coucheInterieure,
            Color32 teinteInterieure,
            float epaisseurTranche,
            out MaillageEditable devant,
            out MaillageEditable derriere)
        {
            normalePlan = math.normalizesafe(normalePlan, new float3(0, 1, 0));
            var fMesh = new MaillageEditable(source.sommets.Count / 2 + 32, source.triangles.Count / 2 + 64);
            var bMesh = new MaillageEditable(source.sommets.Count / 2 + 32, source.triangles.Count / 2 + 64);
            devant = fMesh;
            derriere = bMesh;
            if (source.EstVide) return;

            int nSommets = source.sommets.Count;
            var dists = new float[nSommets];
            var mapDevant = new int[nSommets];
            var mapDerriere = new int[nSommets];
            for (int i = 0; i < nSommets; i++)
            {
                dists[i] = math.dot(normalePlan, source.sommets[i].position) - distancePlan;
                mapDevant[i] = -1;
                mapDerriere[i] = -1;
            }

            int IndexDevant(int i)
            {
                int idx = mapDevant[i];
                if (idx >= 0) return idx;
                idx = fMesh.sommets.Count;
                fMesh.sommets.Add(source.sommets[i]);
                mapDevant[i] = idx;
                return idx;
            }
            int IndexDerriere(int i)
            {
                int idx = mapDerriere[i];
                if (idx >= 0) return idx;
                idx = bMesh.sommets.Count;
                bMesh.sommets.Add(source.sommets[i]);
                mapDerriere[i] = idx;
                return idx;
            }

            var aretesCoupe = new List<(float3 a, float3 b, float3 normaleFace)>(64);

            for (int i = 0; i + 2 < source.triangles.Count; i += 3)
            {
                int i0 = source.triangles[i], i1 = source.triangles[i + 1], i2 = source.triangles[i + 2];
                float d0 = dists[i0], d1 = dists[i1], d2 = dists[i2];
                bool f0 = d0 >= -EPSILON_PLAN, f1 = d1 >= -EPSILON_PLAN, f2 = d2 >= -EPSILON_PLAN;

                if (f0 && f1 && f2)
                {
                    devant.triangles.Add(IndexDevant(i0));
                    devant.triangles.Add(IndexDevant(i1));
                    devant.triangles.Add(IndexDevant(i2));
                    continue;
                }
                if (!f0 && !f1 && !f2)
                {
                    derriere.triangles.Add(IndexDerriere(i0));
                    derriere.triangles.Add(IndexDerriere(i1));
                    derriere.triangles.Add(IndexDerriere(i2));
                    continue;
                }

                // Triangle à cheval : on ordonne pour que le sommet isolé soit en tête (solo, pairA, pairB).
                int solo, pairA, pairB;
                float dSolo, dA, dB;
                bool soloDevant;
                if (f0 != f1 && f0 != f2) { solo = i0; pairA = i1; pairB = i2; dSolo = d0; dA = d1; dB = d2; soloDevant = f0; }
                else if (f1 != f0 && f1 != f2) { solo = i1; pairA = i2; pairB = i0; dSolo = d1; dA = d2; dB = d0; soloDevant = f1; }
                else { solo = i2; pairA = i0; pairB = i1; dSolo = d2; dA = d0; dB = d1; soloDevant = f2; }

                SommetDuBati vSolo = source.sommets[solo];
                SommetDuBati vA = source.sommets[pairA];
                SommetDuBati vB = source.sommets[pairB];
                float tA = math.saturate(dSolo / (dSolo - dA));
                float tB = math.saturate(dSolo / (dSolo - dB));
                SommetDuBati cA = Interpoler(vSolo, vA, tA);
                SommetDuBati cB = Interpoler(vSolo, vB, tB);
                float3 normaleTri = math.normalizesafe(math.cross(vA.position - vSolo.position, vB.position - vSolo.position), new float3(0, 1, 0));

                if (soloDevant)
                {
                    int sIdx = IndexDevant(solo);
                    int aIdxF = devant.sommets.Count; devant.sommets.Add(cA);
                    int bIdxF = devant.sommets.Count; devant.sommets.Add(cB);
                    devant.triangles.Add(sIdx); devant.triangles.Add(aIdxF); devant.triangles.Add(bIdxF);

                    int aIdxB = derriere.sommets.Count; derriere.sommets.Add(cA);
                    int bIdxB = derriere.sommets.Count; derriere.sommets.Add(cB);
                    int pA = IndexDerriere(pairA);
                    int pB = IndexDerriere(pairB);
                    derriere.triangles.Add(aIdxB); derriere.triangles.Add(pA); derriere.triangles.Add(pB);
                    derriere.triangles.Add(aIdxB); derriere.triangles.Add(pB); derriere.triangles.Add(bIdxB);
                    aretesCoupe.Add((cA.position, cB.position, normaleTri));
                }
                else
                {
                    int sIdx = IndexDerriere(solo);
                    int aIdxB = derriere.sommets.Count; derriere.sommets.Add(cA);
                    int bIdxB = derriere.sommets.Count; derriere.sommets.Add(cB);
                    derriere.triangles.Add(sIdx); derriere.triangles.Add(aIdxB); derriere.triangles.Add(bIdxB);

                    int aIdxF = devant.sommets.Count; devant.sommets.Add(cA);
                    int bIdxF = devant.sommets.Count; devant.sommets.Add(cB);
                    int pA = IndexDevant(pairA);
                    int pB = IndexDevant(pairB);
                    devant.triangles.Add(aIdxF); devant.triangles.Add(pA); devant.triangles.Add(pB);
                    devant.triangles.Add(aIdxF); devant.triangles.Add(pB); devant.triangles.Add(bIdxF);
                    aretesCoupe.Add((cB.position, cA.position, normaleTri));
                }
            }

            if (epaisseurTranche > 0.01f && aretesCoupe.Count > 0)
            {
                if (!devant.EstVide)
                    AjouterRebordDeCoupe(devant, aretesCoupe, -normalePlan, epaisseurTranche, coucheInterieure, teinteInterieure);
                if (!derriere.EstVide)
                    AjouterRebordDeCoupe(derriere, aretesCoupe, normalePlan, epaisseurTranche, coucheInterieure, teinteInterieure);
            }
        }

        // Construit une bande de matière intérieure (épaisseur de mur/poutre) le long de chaque arête coupée :
        // même sur un bâtiment creux, une brèche ou un pan arraché montre toujours une vraie tranche épaisse.
        static void AjouterRebordDeCoupe(
            MaillageEditable cible,
            List<(float3 a, float3 b, float3 normaleFace)> aretes,
            float3 normaleTranche,
            float epaisseur,
            byte couche,
            Color32 teinte)
        {
            float3 u = math.abs(normaleTranche.y) < 0.9f
                ? math.normalize(math.cross(new float3(0, 1, 0), normaleTranche))
                : math.normalize(math.cross(new float3(1, 0, 0), normaleTranche));
            float3 v = math.cross(normaleTranche, u);
            uint nPack = EcrireNormale(normaleTranche);
            var etat = new Color32(couche, 128, 70, 0);
            var teinteBord = new Color32(teinte.r, teinte.g, teinte.b, 210);
            var teinteFond = new Color32((byte)(teinte.r * 0.72f), (byte)(teinte.g * 0.72f), (byte)(teinte.b * 0.72f), 140);

            for (int i = 0; i < aretes.Count; i++)
            {
                var (a, b, normaleFace) = aretes[i];
                if (math.distancesq(a, b) < 1e-5f) continue;

                // Direction rentrante dans le plan de coupe : opposée à la normale extérieure du mur.
                float3 rentrant = -normaleFace + normaleTranche * math.dot(normaleFace, normaleTranche);
                float lenR = math.length(rentrant);
                if (lenR < 0.1f)
                {
                    // Arête parallèle à la normale de face : on rabat perpendiculairement à l'arête.
                    rentrant = math.cross(normaleTranche, b - a);
                    lenR = math.length(rentrant);
                }
                if (lenR < 1e-4f) continue;
                rentrant = (rentrant / lenR) * epaisseur;

                float3 aIn = a + rentrant;
                float3 bIn = b + rentrant;

                int idx = cible.sommets.Count;
                cible.sommets.Add(SommetTranche(a, nPack, teinteBord, u, v, etat));
                cible.sommets.Add(SommetTranche(b, nPack, teinteBord, u, v, etat));
                cible.sommets.Add(SommetTranche(bIn, nPack, teinteFond, u, v, etat));
                cible.sommets.Add(SommetTranche(aIn, nPack, teinteFond, u, v, etat));

                float3 triN = math.cross(b - a, aIn - a);
                if (math.dot(triN, normaleTranche) >= 0)
                {
                    cible.triangles.Add(idx); cible.triangles.Add(idx + 1); cible.triangles.Add(idx + 2);
                    cible.triangles.Add(idx); cible.triangles.Add(idx + 2); cible.triangles.Add(idx + 3);
                }
                else
                {
                    cible.triangles.Add(idx); cible.triangles.Add(idx + 2); cible.triangles.Add(idx + 1);
                    cible.triangles.Add(idx); cible.triangles.Add(idx + 3); cible.triangles.Add(idx + 2);
                }
            }
        }

        static SommetDuBati SommetTranche(float3 p, uint nPack, Color32 teinte, float3 u, float3 v, Color32 etat) => new SommetDuBati
        {
            position = p,
            normale = nPack,
            teinte = teinte,
            uv = new float2(math.dot(p, u), math.dot(p, v)),
            etat = etat,
            lieu = new Color32((byte)math.clamp(math.round(p.y * 25.5f), 0, 255), 97, 0, 0),
        };

        // Épaissit un morceau détaché trop mince en un vrai volume 3D fermé (face arrière texturée
        // en pierre/bois intérieur) : évite les feuilles de papier en vol et garantit un collider convexe valide.
        public static void SolidifierMorceau(MaillageEditable morceau, float epaisseur, byte coucheInterieure, Color32 teinteInterieure)
        {
            if (morceau.EstVide) return;
            var bornes = morceau.CalculerBornes();
            float minAxe = math.min(bornes.size.x, math.min(bornes.size.y, bornes.size.z));
            if (minAxe >= epaisseur * 0.85f && morceau.sommets.Count >= 16) return;

            int nbOrig = morceau.sommets.Count;
            int nbTriOrig = morceau.triangles.Count;
            // Limite de sécurité pour ne jamais doubler un gros maillage complexe inutilement.
            if (nbTriOrig > 2400) return;

            var etatDos = new Color32(coucheInterieure, 110, 80, 0);
            var teinteDos = new Color32((byte)(teinteInterieure.r * 0.78f), (byte)(teinteInterieure.g * 0.78f), (byte)(teinteInterieure.b * 0.78f), 180);

            for (int i = 0; i < nbOrig; i++)
            {
                var s = morceau.sommets[i];
                float3 n = LireNormale(s.normale);
                s.position -= n * epaisseur;
                s.normale = EcrireNormale(-n);
                s.teinte = teinteDos;
                s.etat = etatDos;
                morceau.sommets.Add(s);
            }
            for (int i = 0; i + 2 < nbTriOrig; i += 3)
            {
                morceau.triangles.Add(morceau.triangles[i] + nbOrig);
                morceau.triangles.Add(morceau.triangles[i + 2] + nbOrig);
                morceau.triangles.Add(morceau.triangles[i + 1] + nbOrig);
            }
        }

        // Partitionne automatiquement un bâtiment entier en cellules structurelles cohérentes
        // (niveaux d'étages + travées architecturales + plans légèrement inclinés pour des cassures organiques).
        public static List<MaillageEditable> PartitionnerEnCellules(
            MaillageEditable complet,
            MatieresDeMontagne matieres,
            float tailleCible,
            uint graine,
            int maxCellules = 44)
        {
            var cellules = new List<MaillageEditable>();
            if (complet.EstVide) return cellules;

            var bornes = complet.CalculerBornes();
            var hasard = new Unity.Mathematics.Random(math.max(1u, graine * 747796405u + 17u));
            var dominante = MatierePhysique.PourCouche(matieres, complet.CoucheDominante());
            byte coucheIn = MatierePhysique.CoucheInterieure(matieres, dominante);
            var teinteIn = new Color32(178, 174, 166, 255);

            // 1. Découpe horizontale suivant les niveaux d'étages (rdc, étages, toiture/créneaux).
            var tranchesY = new List<MaillageEditable> { complet.Cloner() };
            float yBas = math.max(0f, bornes.min.y);
            float hauteur = bornes.max.y - yBas;
            float pasY = math.clamp(tailleCible * 1.05f, 2.2f, 3.3f);
            int nCoupesY = math.clamp((int)math.floor(hauteur / pasY), 1, 5);
            for (int k = 1; k <= nCoupesY; k++)
            {
                float yCoupe = yBas + hauteur * k / (nCoupesY + 1) + hasard.NextFloat(-0.18f, 0.18f);
                float3 inclinaison = math.normalize(new float3(hasard.NextFloat(-0.08f, 0.08f), 1f, hasard.NextFloat(-0.08f, 0.08f)));
                float dPlan = math.dot(inclinaison, new float3(bornes.center.x, yCoupe, bornes.center.z));
                var suivantes = new List<MaillageEditable>(tranchesY.Count + 1);
                foreach (var morceau in tranchesY)
                {
                    CouperParPlan(morceau, inclinaison, dPlan, coucheIn, teinteIn, dominante.epaisseurTranche, out var haut, out var bas);
                    if (!bas.EstVide) suivantes.Add(bas);
                    if (!haut.EstVide) suivantes.Add(haut);
                }
                tranchesY = suivantes;
            }

            // 2. Découpe verticale le long de X et Z selon l'emprise du bâtiment.
            foreach (var tranche in tranchesY)
            {
                var pile = new Queue<MaillageEditable>();
                pile.Enqueue(tranche);
                while (pile.Count > 0)
                {
                    var courant = pile.Dequeue();
                    var b = courant.CalculerBornes();
                    bool couperX = b.size.x > tailleCible * 1.18f;
                    bool couperZ = b.size.z > tailleCible * 1.18f;
                    if ((!couperX && !couperZ) || cellules.Count + pile.Count >= maxCellules)
                    {
                        cellules.Add(courant);
                        continue;
                    }
                    bool axeX = couperX && (!couperZ || b.size.x >= b.size.z);
                    float3 n = axeX
                        ? math.normalize(new float3(1f, hasard.NextFloat(-0.14f, 0.14f), hasard.NextFloat(-0.12f, 0.12f)))
                        : math.normalize(new float3(hasard.NextFloat(-0.12f, 0.12f), hasard.NextFloat(-0.14f, 0.14f), 1f));
                    float3 pt = (float3)b.center + (axeX
                        ? new float3(hasard.NextFloat(-0.22f, 0.22f) * b.size.x * 0.4f, 0, 0)
                        : new float3(0, 0, hasard.NextFloat(-0.22f, 0.22f) * b.size.z * 0.4f));
                    CouperParPlan(courant, n, math.dot(n, pt), coucheIn, teinteIn, dominante.epaisseurTranche, out var a, out var bb);
                    if (!a.EstVide && !bb.EstVide)
                    {
                        pile.Enqueue(a);
                        pile.Enqueue(bb);
                    }
                    else
                    {
                        cellules.Add(courant);
                    }
                }
            }

            // Filtre les copeaux minuscules (< 4 triangles ou boîte quasi nulle).
            cellules.RemoveAll(c => c.NombreTriangles < 4 || c.CalculerBornes().size.magnitude < 0.25f);
            return cellules;
        }

        // Sous-fracture dynamique d'une cellule frappée par un boulet, une explosion ou une chute lourde :
        // découpe en 2 à `nombreCible` éclats irréguliers autour du point d'impact local.
        public static List<MaillageEditable> SubFracturer(
            MaillageEditable source,
            float3 impactLocal,
            int nombreCible,
            byte coucheInterieure,
            Color32 teinteInterieure,
            float epaisseurTranche,
            uint graine)
        {
            var morceaux = new List<MaillageEditable> { source.Cloner() };
            if (source.EstVide || nombreCible <= 1) return morceaux;

            var hasard = new Unity.Mathematics.Random(math.max(1u, graine * 2654435761u + 91u));
            int iterations = 0;
            while (morceaux.Count < nombreCible && iterations < nombreCible * 3)
            {
                iterations++;
                // Choisir le plus gros morceau pour une répartition réaliste.
                int best = -1;
                float bestVol = 0f;
                for (int i = 0; i < morceaux.Count; i++)
                {
                    var s = morceaux[i].CalculerBornes().size;
                    float vol = s.x * s.y * s.z + s.magnitude * 0.1f;
                    if (morceaux[i].NombreTriangles >= 10 && vol > bestVol) { bestVol = vol; best = i; }
                }
                if (best < 0) break;

                var cible = morceaux[best];
                var b = cible.CalculerBornes();
                if (b.size.magnitude < 0.45f) break;

                // Plan orienté le long de l'axe le plus long + bruit organique, biaisé vers le point d'impact.
                float3 axePrincipal = b.size.x >= b.size.y && b.size.x >= b.size.z ? new float3(1, 0, 0)
                    : b.size.y >= b.size.z ? new float3(0, 1, 0) : new float3(0, 0, 1);
                float3 n = math.normalizesafe(axePrincipal + hasard.NextFloat3(-0.65f, 0.65f), new float3(0, 1, 0));
                float3 centre = math.lerp((float3)b.center, math.clamp(impactLocal, (float3)b.min, (float3)b.max), 0.35f);
                centre += hasard.NextFloat3(-0.15f, 0.15f) * (float3)b.size;

                CouperParPlan(cible, n, math.dot(n, centre), coucheInterieure, teinteInterieure, epaisseurTranche, out var a, out var bb);
                if (!a.EstVide && !bb.EstVide && a.NombreTriangles >= 4 && bb.NombreTriangles >= 4)
                {
                    morceaux[best] = a;
                    morceaux.Add(bb);
                }
            }
            return morceaux;
        }

        // Construit un bloc de débris irrégulier texturé (pierre cassée ou éclat de bois) pour les éclats fins.
        public static Mesh CreerBlocIrregulier(byte couche, Color32 teinte, float rayon, uint graine, bool allonge = false)
        {
            var r = new Unity.Mathematics.Random(math.max(1u, graine * 1597334677u + 3u));
            var edit = new MaillageEditable(24, 36);
            // Octaèdre subdivisé déformé en bloc anguleux.
            float3 echelle = allonge
                ? new float3(rayon * 2.4f, rayon * 0.38f, rayon * 0.48f)
                : new float3(rayon * r.NextFloat(0.7f, 1.3f), rayon * r.NextFloat(0.6f, 1.2f), rayon * r.NextFloat(0.7f, 1.3f));

            var coins = new float3[]
            {
                new float3(-1, -1, -1), new float3( 1, -1, -1), new float3( 1,  1, -1), new float3(-1,  1, -1),
                new float3(-1, -1,  1), new float3( 1, -1,  1), new float3( 1,  1,  1), new float3(-1,  1,  1),
            };
            for (int i = 0; i < coins.Length; i++)
                coins[i] = coins[i] * echelle * r.NextFloat(0.72f, 1.18f);

            int[,] faces =
            {
                { 0, 3, 2, 1 }, { 4, 5, 6, 7 }, { 0, 1, 5, 4 },
                { 2, 3, 7, 6 }, { 0, 4, 7, 3 }, { 1, 2, 6, 5 },
            };
            var etat = new Color32(couche, (byte)r.NextInt(80, 180), 80, 0);
            for (int f = 0; f < 6; f++)
            {
                float3 p0 = coins[faces[f, 0]], p1 = coins[faces[f, 1]], p2 = coins[faces[f, 2]], p3 = coins[faces[f, 3]];
                float3 n = math.normalizesafe(math.cross(p1 - p0, p2 - p0), new float3(0, 1, 0));
                float3 u = math.abs(n.y) < 0.9f ? math.normalize(math.cross(new float3(0, 1, 0), n)) : new float3(1, 0, 0);
                float3 v = math.cross(n, u);
                uint nPack = EcrireNormale(n);
                int b = edit.sommets.Count;
                edit.sommets.Add(SommetTranche(p0, nPack, teinte, u, v, etat));
                edit.sommets.Add(SommetTranche(p1, nPack, teinte, u, v, etat));
                edit.sommets.Add(SommetTranche(p2, nPack, teinte, u, v, etat));
                edit.sommets.Add(SommetTranche(p3, nPack, teinte, u, v, etat));
                edit.triangles.Add(b); edit.triangles.Add(b + 1); edit.triangles.Add(b + 2);
                edit.triangles.Add(b); edit.triangles.Add(b + 2); edit.triangles.Add(b + 3);
            }
            return edit.VersMesh("Bloc_" + graine);
        }

        // Estime la masse physique réelle (kg) d'un morceau en tenant compte de son volume effectif et de sa matière.
        public static float EstimerMasse(MaillageEditable m, ProprietesMatiere p)
        {
            if (m == null || m.EstVide) return 10f;
            var b = m.CalculerBornes();
            m.CalculerCentroide(out float aire);
            // Volume d'une coque épaisse borné par le volume englobant : évite de surestimer une pièce creuse.
            float volBoite = math.max(0.01f, b.size.x * b.size.y * b.size.z);
            float volParoi = math.max(0.008f, aire * p.epaisseurTranche * 0.65f);
            float volume = math.min(volBoite * 0.65f, volParoi);
            return math.clamp(volume * p.densite, 6f, 2400f);
        }

        static SommetDuBati Interpoler(SommetDuBati a, SommetDuBati b, float t)
        {
            float3 n = math.normalizesafe(math.lerp(LireNormale(a.normale), LireNormale(b.normale), t), new float3(0, 1, 0));
            return new SommetDuBati
            {
                position = math.lerp(a.position, b.position, t),
                normale = EcrireNormale(n),
                teinte = Color32.Lerp(a.teinte, b.teinte, t),
                uv = math.lerp(a.uv, b.uv, t),
                // La couche de matière (etat.r) est un indice discret : ne jamais l'interpoler.
                etat = t < 0.5f ? a.etat : b.etat,
                lieu = new Color32((byte)math.round(math.lerp(a.lieu.r, b.lieu.r, t)), a.lieu.g, 0, 0),
            };
        }
    }
}
