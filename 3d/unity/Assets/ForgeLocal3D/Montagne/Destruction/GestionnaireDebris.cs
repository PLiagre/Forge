using System;
using System.Collections.Generic;
using UnityEngine;

namespace Forge.Montagne.Destruction
{
    // Gouverneur global des débris physiques, des éclats, des impacts persistants et des compteurs de télémétrie.
    // Garantit un rafraîchissement fluide même lors de la destruction complète de tout un village en figeant
    // au sol les gravats déjà immobilisés au-delà du budget actif, sans jamais les faire disparaître brutalement.
    public sealed class GestionnaireDebris : MonoBehaviour
    {
        public const int MAX_DEBRIS_ACTIFS = 320;
        public const int MAX_DEBRIS_FIGES = 480;
        public const int MAX_ECLATS = 220;
        public const int MAX_MARQUES = 260;

        public static GestionnaireDebris Instance { get; private set; }

        readonly List<DebrisPhysique> actifs = new List<DebrisPhysique>(MAX_DEBRIS_ACTIFS + 32);
        readonly Queue<GameObject> figes = new Queue<GameObject>(MAX_DEBRIS_FIGES + 32);
        readonly Queue<GameObject> eclats = new Queue<GameObject>(MAX_ECLATS + 32);
        readonly Queue<GameObject> marques = new Queue<GameObject>(MAX_MARQUES + 32);
        readonly List<StructureDestructible> structures = new List<StructureDestructible>(64);
        readonly List<Mesh> maillagesDetruire = new List<Mesh>(512);

        public int TotalFractures { get; set; }
        public int TotalDebrisCrees { get; private set; }
        public int TotalEffondrements { get; set; }
        public int TotalCollisionsSecondaires { get; set; }
        public int TotalImpactsProjectiles { get; set; }
        public int TotalExplosions { get; set; }

        public int DebrisActifs => actifs.Count;
        public int DebrisFiges => figes.Count;
        public IReadOnlyList<StructureDestructible> Structures => structures;

        void Awake()
        {
            Instance = this;
        }

        void OnDestroy()
        {
            Vider();
            if (Instance == this) Instance = null;
        }

        public void InscrireStructure(StructureDestructible s)
        {
            if (s != null && !structures.Contains(s)) structures.Add(s);
        }

        public void DesinscrireStructure(StructureDestructible s)
        {
            structures.Remove(s);
        }

        public void CompterStructures(out int intacts, out int endommages, out int detruits)
        {
            intacts = 0; endommages = 0; detruits = 0;
            for (int i = 0; i < structures.Count; i++)
            {
                var s = structures[i];
                if (s == null) continue;
                float r = s.RatioIntact;
                if (r >= 0.99f) intacts++;
                else if (r > 0.22f) endommages++;
                else detruits++;
            }
        }

        public bool PeutSousFracturer() => actifs.Count < MAX_DEBRIS_ACTIFS - 24;

        public void SuivreMaillage(Mesh m)
        {
            if (m != null) maillagesDetruire.Add(m);
        }

        public void InscrireDebris(DebrisPhysique d)
        {
            if (d == null) return;
            actifs.Add(d);
            TotalDebrisCrees++;
            MaintenirBudgetDebris();
        }

        public void RetirerDebris(DebrisPhysique d)
        {
            actifs.Remove(d);
        }

        public void InscrireEclat(GameObject go)
        {
            if (go == null) return;
            eclats.Enqueue(go);
            while (eclats.Count > MAX_ECLATS)
            {
                var vieux = eclats.Dequeue();
                if (vieux != null) Destroy(vieux);
            }
        }

        public void InscrireMarque(GameObject go)
        {
            if (go == null) return;
            marques.Enqueue(go);
            while (marques.Count > MAX_MARQUES)
            {
                var vieille = marques.Dequeue();
                if (vieille != null) Destroy(vieille);
            }
        }

        void Update()
        {
            // Nettoie les références détruites et fige uniquement les gravats vraiment posés et immobiles au sol.
            for (int i = actifs.Count - 1; i >= 0; i--)
            {
                if (actifs[i] == null) { actifs.RemoveAt(i); continue; }
                if (actifs.Count > MAX_DEBRIS_ACTIFS * 3 / 4 && actifs[i].EstStabiliseAuSol)
                {
                    FigerDebris(i);
                }
            }
        }

        void MaintenirBudgetDebris()
        {
            // Ne jamais figer un débris encore en vol : seuls les blocs stabilisés au sol deviennent statiques ;
            // si le plafond absolu est dépassé en plein barrage, on détruit le plus ancien petit débris.
            const int PLAFOND_VOL = MAX_DEBRIS_ACTIFS + 110;
            while (actifs.Count > MAX_DEBRIS_ACTIFS)
            {
                int stabilise = -1;
                for (int i = 0; i < actifs.Count; i++)
                {
                    if (actifs[i] != null && actifs[i].EstStabiliseAuSol) { stabilise = i; break; }
                }
                if (stabilise >= 0)
                {
                    FigerDebris(stabilise);
                    continue;
                }
                if (actifs.Count <= PLAFOND_VOL) break;
                // Plus aucun débris au sol et plafond atteint : supprimer le plus léger en vol au lieu de le figer en l'air.
                int plusLeger = 0;
                float minMasse = float.MaxValue;
                for (int i = 0; i < actifs.Count; i++)
                {
                    if (actifs[i] != null && actifs[i].masse < minMasse) { minMasse = actifs[i].masse; plusLeger = i; }
                }
                var aRetirer = actifs[plusLeger];
                actifs.RemoveAt(plusLeger);
                if (aRetirer != null) Destroy(aRetirer.gameObject);
            }
        }

        // Convertit un bloc au repos en gravat statique pour libérer la simulation PhysX tout en conservant le tas visuel.
        void FigerDebris(int index)
        {
            var d = actifs[index];
            actifs.RemoveAt(index);
            if (d == null) return;
            var go = d.gameObject;
            var rb = go.GetComponent<Rigidbody>();
            if (rb != null) Destroy(rb);
            Destroy(d);
            figes.Enqueue(go);
            while (figes.Count > MAX_DEBRIS_FIGES)
            {
                var vieux = figes.Dequeue();
                if (vieux != null) Destroy(vieux);
            }
        }

        public void Vider()
        {
            for (int i = 0; i < actifs.Count; i++) if (actifs[i] != null) Destroy(actifs[i].gameObject);
            actifs.Clear();
            while (figes.Count > 0) { var g = figes.Dequeue(); if (g != null) Destroy(g); }
            while (eclats.Count > 0) { var g = eclats.Dequeue(); if (g != null) Destroy(g); }
            while (marques.Count > 0) { var g = marques.Dequeue(); if (g != null) Destroy(g); }
            for (int i = 0; i < maillagesDetruire.Count; i++) if (maillagesDetruire[i] != null) Destroy(maillagesDetruire[i]);
            maillagesDetruire.Clear();
            structures.Clear();
            TotalFractures = 0;
            TotalDebrisCrees = 0;
            TotalEffondrements = 0;
            TotalCollisionsSecondaires = 0;
            TotalImpactsProjectiles = 0;
            TotalExplosions = 0;
        }
    }
}
