using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Ce qui fait vivre la cité : les objets que `RangementDeLaCite` a mis à leur place et les clôtures des cours, fondus par
    // carreaux, la fumée des cheminées et la flamme des torches. Quand la ville change, seuls les carreaux qui changent se refont.
    public sealed partial class CiteDeMontagne
    {
        const float CARREAU_DU_SEMIS = 24;
        // Un carreau de petites choses : ce qu'il porte, là où il se pose, et l'empreinte qui dit s'il a changé.
        sealed class Carreau
        {
            public Ouvrages.Composeur c; public float3 origine; public uint empreinte; public Batiment objet;
            public void Signer() { empreinte = math.hash(origine); foreach (var p in c.m.poses) empreinte = math.hash(new uint4(empreinte, (uint)p.piece, math.hash(p.ou), math.hash(new float3(p.angle, p.echelle.x, p.pente)))); }
        }
        readonly Dictionary<int2, Carreau> semis = new Dictionary<int2, Carreau>(), bordures = new Dictionary<int2, Carreau>();
        Fumees fumees; readonly List<(Transform objet, float rang)> meules = new List<(Transform, float)>(); float entassees = -1;

        public RangementDeLaCite Rangement { get; private set; }

        // Range la cité telle qu'elle est : le calcul se fait sur un fil de travail, les maillages à raison de quelques-uns par image.
        IEnumerator Meubler()
        {
            var batis = Batis(); var eux = voisins; int forteresse = EtapeDeLaForteresse, murailles = EtapeDeLEnceinte; bool demonte = ouverts.TryGetValue((ClientCite.FORTERESSE, -1), out var travaux) && travaux.tombe;
            var plan = Task.Run(() => new RangementDeLaCite(Site, ville.Kit, batis, eux, l => Maisons[l.Rang].maison, Sol, arbresDesCours)); while (!plan.IsCompleted) yield return null; if (plan.IsFaulted) throw plan.Exception.GetBaseException(); var rangement = plan.Result;
            foreach (var c in Creuses()) rangement.Reserver(P(c.Milieu), 1.9f);
            foreach (var o in ouverts.Values) Installer(o, rangement); // les tas et les grues d'abord : le reste s'en écarte
            var calcul = Task.Run(() => { rangement.Ranger(forteresse, murailles, demonte ? o => o.JusquA == forteresse : (System.Func<OuvrageDuSite, bool>)null); var objets = Semis(rangement); var clotures = Clotures(batis, eux); foreach (var q in objets.Values.Concat(clotures.Values)) q.Signer(); return (objets, clotures); });
            while (!calcul.IsCompleted) yield return null;
            if (calcul.IsFaulted) throw calcul.Exception.GetBaseException();
            var fait = Rejoindre(semis, calcul.Result.objets, CARREAU_DU_SEMIS, 1, 2, "Objets ", ville.Semer); while (fait.MoveNext()) yield return null;
            fait = Rejoindre(bordures, calcul.Result.clotures, CARREAU_DES_CLOTURES, 1.2f, 1.5f, "Clôtures ", ville.Border); while (fait.MoveNext()) yield return null;
            if (Rangement == null)
                foreach (var d in rangement.Details) if (d.raison == "champ") { var meule = ville.Disposer(d.piece, d.ou, d.cap, (uint)meules.Count); meule.passager = true; meules.Add((meule.objet.transform, math.frac(meules.Count * 0.618f))); }
            Rangement = rangement;

            var conduits = new List<Vector3>();
            foreach (var b in ville.Batiments) if (b.maison != null && !b.passager) foreach (var c in b.maison.conduits) conduits.Add(b.objet.transform.TransformPoint(c));
            if (fumees == null) fumees = Enfant("Feux").AddComponent<Fumees>(); fumees.Poser(ville.reglages, conduits, rangement.Flammes.ConvertAll(f => (Vector3)f));
            Entasser(ville.Ambiance.Actuelle.meules);
            Debug.Log("MONTAGNE : " + rangement.Details.Count + " objets, " + fumees.NombreDeFoyers + " cheminées, " + fumees.NombreDeTorches + " torches");
        }

        Dictionary<int2, Carreau> Semis(RangementDeLaCite rangement)
        {
            var carreaux = new Dictionary<int2, Carreau>();
            foreach (var d in rangement.Details)
            {
                if (d.raison == "champ") continue; // une meule monte et s'en va avec la moisson : elle reste seule
                var c = (int2)math.floor(d.ou.xz / CARREAU_DU_SEMIS);
                if (!carreaux.TryGetValue(c, out var f)) { carreaux[c] = f = new Carreau { origine = new float3((c.x + 0.5f) * CARREAU_DU_SEMIS, d.ou.y, (c.y + 0.5f) * CARREAU_DU_SEMIS), c = new Ouvrages.Composeur(ville.Kit, Graine(c.x * 131 + c.y, 41), 2) }; f.c.m.teintes = CompositionDeMaison.TeinterUnObjet(ville.Kit.Matieres, Graine(c.x * 131 + c.y, 42)); }
                f.c.Poser(d.piece, d.ou - f.origine, math.radians(d.cap), null, new float2(d.ou.x, d.ou.z) * 0.37f, 0, d.mural);
            }
            return carreaux;
        }

        // Fait de `anciens` ce que dit `neufs` : le nouveau carreau est là avant que l'ancien ne parte.
        IEnumerator Rejoindre(Dictionary<int2, Carreau> anciens, Dictionary<int2, Carreau> neufs, float cote, float mur, float faite, string nom, System.Func<MaisonComposee, Vector3, string, Batiment> poser)
        {
            double debut = Time.realtimeSinceStartupAsDouble;
            foreach (var p in neufs)
            {
                anciens.TryGetValue(p.Key, out var ancien); if (ancien != null && ancien.empreinte == p.Value.empreinte) continue;
                p.Value.objet = poser(p.Value.c.Finir(new float4(-cote, -cote, cote, cote) / 2, mur, faite), p.Value.origine, nom + p.Key.x + " " + p.Key.y); if (ancien != null) ville.Retirer(ancien.objet); anciens[p.Key] = p.Value;
                if (Batie && Time.realtimeSinceStartupAsDouble - debut > 0.004) { yield return null; debut = Time.realtimeSinceStartupAsDouble; }
            }
            foreach (var c in anciens.Keys.Where(c => !neufs.ContainsKey(c)).ToList()) { ville.Retirer(anciens[c].objet); anciens.Remove(c); }
        }

        // Les meules d'un champ montent l'une après l'autre avec la moisson, et s'en vont de même dans l'hiver.
        void Entasser(float part)
        {
            if (math.abs(part - entassees) < 0.002f) return; entassees = part;
            foreach (var (objet, rang) in meules)
            {
                float p = math.saturate((part * 1.15f - rang) / 0.15f); objet.gameObject.SetActive(p > 0.03f); objet.localScale = new Vector3(math.lerp(0.6f, 1, p), p, math.lerp(0.6f, 1, p));
            }
        }
    }
}
