using System.Collections.Generic;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Ce qui fait vivre la cité : les objets que `RangementDeLaCite` a mis à leur place, fondus par carreaux, la fumée des
    // cheminées et la flamme des torches.
    public sealed partial class CiteDeMontagne
    {
        const float CARREAU_DU_SEMIS = 24;
        Fumees fumees;

        public RangementDeLaCite Rangement { get; private set; }

        void Meubler(List<LotDuSite> batis, Voisinage voisins)
        {
            Rangement = new RangementDeLaCite(Site, ville.Kit, batis, voisins, l => Maisons[l.Rang].maison, Sol, arbresDesCours).Ranger(EtapeDeLaForteresse, EtapeDeLEnceinte);
            var carreaux = new Dictionary<int2, Ouvrages.Composeur>(); var origines = new Dictionary<int2, float3>();
            foreach (var d in Rangement.Details)
            {
                var c = (int2)math.floor(d.ou.xz / CARREAU_DU_SEMIS);
                if (!carreaux.TryGetValue(c, out var f)) { origines[c] = new float3((c.x + 0.5f) * CARREAU_DU_SEMIS, d.ou.y, (c.y + 0.5f) * CARREAU_DU_SEMIS); carreaux[c] = f = new Ouvrages.Composeur(ville.Kit, Graine(c.x * 131 + c.y, 41), 2); f.m.teintes = CompositionDeMaison.TeinterUnObjet(ville.Kit.Matieres, Graine(c.x * 131 + c.y, 42)); }
                f.Poser(d.piece, d.ou - origines[c], math.radians(d.cap), null, new float2(d.ou.x, d.ou.z) * 0.37f, 0, d.mural);
            }
            const float M = CARREAU_DU_SEMIS / 2;
            foreach (var p in carreaux) ville.Semer(p.Value.Finir(new float4(-M, -M, M, M), 1, 2), origines[p.Key], "Objets " + p.Key.x + " " + p.Key.y);

            var conduits = new List<Vector3>();
            foreach (var b in ville.Batiments) if (b.maison != null) foreach (var c in b.maison.conduits) conduits.Add(b.objet.transform.TransformPoint(c));
            fumees = Enfant("Feux").AddComponent<Fumees>(); fumees.Poser(ville.reglages, conduits, Rangement.Flammes.ConvertAll(f => (Vector3)f));
            Debug.Log("MONTAGNE : " + Rangement.Details.Count + " objets, " + fumees.NombreDeFoyers + " cheminées, " + fumees.NombreDeTorches + " torches");
        }
    }
}
