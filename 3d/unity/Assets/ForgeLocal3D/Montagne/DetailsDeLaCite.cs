using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Ce qui fait vivre la cité : les objets que `RangementDeLaCite` a mis à leur place, les friches et les clôtures des cours, fondus
    // par carreaux, la fumée des cheminées et la flamme des torches. Quand la ville change, seuls les carreaux qui changent se refont.
    public sealed partial class CiteDeMontagne
    {
        const float CARREAU_DU_SEMIS = 24;
        // Un carreau de petites choses : ce qu'il porte, là où il se pose, et l'empreinte qui dit s'il a changé.
        sealed class Carreau
        {
            public Ouvrages.Composeur c; public float3 origine; public uint empreinte; public Batiment objet;
            public void Signer() { empreinte = math.hash(origine); foreach (var p in c.m.poses) empreinte = math.hash(new uint4(empreinte, (uint)p.piece, math.hash(p.ou), math.hash(new float4(p.angle, p.echelle.xy, p.pente)))); }
        }
        readonly Dictionary<int2, Carreau> semis = new Dictionary<int2, Carreau>(), bordures = new Dictionary<int2, Carreau>(), friches = new Dictionary<int2, Carreau>();
        Fumees fumees; readonly List<(Transform objet, float rang)> meules = new List<(Transform, float)>(); float entassees = -1;

        public RangementDeLaCite Rangement { get; private set; }

        // ---------- Les parcelles vides ----------

        readonly HashSet<int> enFriche = new HashSet<int>(); bool frichesVues = true; // les lots que leurs voisins occupent en attendant une maison

        // Les lots que le monde dit pris : une maison, un chantier, un puits, une ruine, une promesse.
        public static HashSet<int> Pris(CiteLue c)
        {
            var pris = new HashSet<int>(c.Maisons.Select(m => m.Lot)); pris.UnionWith(c.Puits); pris.UnionWith(c.Ruines.Select(r => r.Lot));
            pris.UnionWith(c.Chantiers.Where(x => x.Ouvrage == ClientCite.MAISON).Select(x => x.Lot)); pris.UnionWith(c.Promis.Where(p => p.ouvrage == ClientCite.MAISON).Select(p => p.lot)); return pris;
        }

        // Accorde les friches à ce que le monde dit aujourd'hui, et rend celles qui viennent de s'en aller ou de revenir.
        List<Scene> Enfricher()
        {
            var pris = Pris(Etat); var bougent = scenes.Friches.Keys.Where(l => enFriche.Contains(l) == pris.Contains(l)).ToList(); foreach (int l in bougent) if (!enFriche.Remove(l)) enFriche.Add(l);
            return bougent.SelectMany(l => scenes.Friches[l]).ToList();
        }
        IEnumerable<Scene> Friches => enFriche.OrderBy(l => l).SelectMany(l => scenes.Friches[l]);

        // Montre ou retire ce qui encombre les parcelles vides : on choisit mieux où bâtir sur un sol nu.
        public void MontrerLesFriches(bool oui) { frichesVues = oui; foreach (var c in friches.Values) c.objet.objet.SetActive(oui); }

        // ---------- Devant l'ennemi ----------

        // Qui a des bêtes hors les murs les rentre quand l'ennemi approche, ou les perd. Et la ville rase ce qui l'abriterait à portée de ses arbalètes, il brûle le reste : tant qu'il est là, ni bête, ni
        // haie, ni clôture. Ses troupes passent partout où n'est pas une maison.
        static readonly HashSet<string> BETES = new HashSet<string> { "boeufs", "chat", "cheval_0", "cheval_1", "chevre_0", "chien_0", "chien_1", "coq", "mouton_0", "mouton_1", "mouton_2", "mulet_bate", "oie_0", "oie_1", "porc_0", "porc_1", "porcelet", "poule_0", "poule_1", "vache_0", "vache_1", "vache_2" };
        static readonly string[] CLOTURES = { "cloture_", "haie_", "muret_", "mur_de_clos_", "mur_enduit_", "claie", "portillon", "pilier_de_clos", "tete_de_muret" };
        static bool Clot(string piece) { foreach (string c in CLOTURES) if (piece.StartsWith(c, System.StringComparison.Ordinal)) return true; return false; }
        bool rentrees; bool ARentrer => (EnArmes || Etat.Siege != null) && EtapeDeLEnceinte > 0;
        // Cette pièce reste-t-elle là, quand l'ennemi est devant ces murs ; nuls en paix.
        public static bool Reste(string piece, float2 ou, float2[] murs) => murs == null || !BETES.Contains(piece) && !Clot(piece) || SolLibre.Dedans(murs, ou);
        // Ce qu'on voit de ce qui a été rangé.
        List<Detail> restent; (RangementDeLaCite, bool, int) restes;
        List<Detail> Restent() { var cle = (Rangement, rentrees, EtapeDeLEnceinte); if (restent == null || !cle.Equals(restes)) { restes = cle; var murs = MursFermes(); restent = murs == null ? Rangement.Details : Rangement.Details.Where(d => Reste(d.piece, d.ou.xz, murs)).ToList(); } return restent; }

        // Accorde ce qui est hors les murs à ce que le monde dit d'un siège : seuls les carreaux qui changent se refont.
        IEnumerator Rentrer()
        {
            if (Rangement == null || rentrees == ARentrer) yield break; rentrees = ARentrer; var rangement = Rangement; var murs = MursFermes(); var batis = Batis(); var eux = voisins;
            var calcul = Task.Run(() => (objets: Semis(rangement, false, murs), vagues: Semis(rangement, true, murs), clotures: Clotures(batis, eux, murs))); while (!calcul.IsCompleted) yield return null; if (calcul.IsFaulted) throw calcul.Exception.GetBaseException();
            for (var f = Rejoindre(semis, calcul.Result.objets, CARREAU_DU_SEMIS, 1, 2, "Objets ", Semer); f.MoveNext();) yield return null; for (var f = Rejoindre(friches, calcul.Result.vagues, CARREAU_DU_SEMIS, 1, 2, "Friches ", SemerUneFriche); f.MoveNext();) yield return null;
            for (var f = Rejoindre(bordures, calcul.Result.clotures, CARREAU_DES_CLOTURES, 1.2f, 1.5f, "Clôtures ", ville.Border); f.MoveNext();) yield return null;
        }
        // L'enceinte dont l'ennemi fait le tour ; nulle quand il n'y en a pas, ou que la ville est en paix.
        float2[] MursFermes() => rentrees ? Site.Enceintes[EtapeDeLEnceinte - 1].Contour.Select(P).ToArray() : null;
        Batiment Semer(MaisonComposee m, Vector3 ou, string nom) => ville.Semer(m, ou, nom, CARREAU_DU_SEMIS);
        Batiment SemerUneFriche(MaisonComposee m, Vector3 ou, string nom) { var b = Semer(m, ou, nom); b.objet.SetActive(frichesVues); return b; }

        // Range la cité telle qu'elle est : le calcul se fait sur un fil de travail, les maillages à raison de quelques-uns par image.
        IEnumerator Meubler()
        {
            var batis = Batis(); var eux = voisins; var occupes = scenes.Scenes.Concat(Friches).ToList(); int forteresse = EtapeDeLaForteresse, murailles = EtapeDeLEnceinte; bool demonte = ouverts.TryGetValue((ClientCite.FORTERESSE, -1), out var travaux) && travaux.tombe;
            var plan = Task.Run(() => new RangementDeLaCite(Site, ville.Kit, batis, eux, l => Maisons[l.Rang].maison, Sol, arbresDesCours, occupes, scenes.Sentiers, Etat.Maitre == SAVOIE)); while (!plan.IsCompleted) yield return null; if (plan.IsFaulted) throw plan.Exception.GetBaseException(); var rangement = plan.Result;
            foreach (var c in Creuses()) rangement.Reserver(P(c.Milieu), 1.9f);
            foreach (var o in ouverts.Values) Installer(o, rangement); // les tas et les grues d'abord : le reste s'en écarte
            rentrees = ARentrer; var murs = MursFermes();
            var calcul = Task.Run(() => { rangement.Ranger(forteresse, murailles, demonte ? o => o.JusquA == forteresse : (System.Func<OuvrageDuSite, bool>)null); return (objets: Semis(rangement, false, murs), vagues: Semis(rangement, true, murs), clotures: Clotures(batis, eux, murs)); });
            while (!calcul.IsCompleted) yield return null;
            if (calcul.IsFaulted) throw calcul.Exception.GetBaseException();
            var fait = Rejoindre(semis, calcul.Result.objets, CARREAU_DU_SEMIS, 1, 2, "Objets ", Semer); while (fait.MoveNext()) yield return null;
            fait = Rejoindre(friches, calcul.Result.vagues, CARREAU_DU_SEMIS, 1, 2, "Friches ", SemerUneFriche); while (fait.MoveNext()) yield return null;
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

        // Les carreaux de ce qu'il a rangé, signés. `murs` : ceux qu'on assiège, hors desquels tout ne reste pas ; nuls en paix.
        Dictionary<int2, Carreau> Semis(RangementDeLaCite rangement, bool friche, float2[] murs)
        {
            var carreaux = new Dictionary<int2, Carreau>();
            foreach (var d in rangement.Details)
            {
                if (d.friche != friche || d.raison == "champ" || !Reste(d.piece, d.ou.xz, murs)) continue; // une meule de champ monte et s'en va avec la moisson : elle reste seule
                var c = (int2)math.floor(d.ou.xz / CARREAU_DU_SEMIS);
                if (!carreaux.TryGetValue(c, out var f)) { carreaux[c] = f = new Carreau { origine = new float3((c.x + 0.5f) * CARREAU_DU_SEMIS, d.ou.y, (c.y + 0.5f) * CARREAU_DU_SEMIS), c = new Ouvrages.Composeur(ville.Kit, Graine(c.x * 131 + c.y, 41), 2) }; f.c.m.teintes = CompositionDeMaison.TeinterUnObjet(ville.Kit.Matieres, Graine(c.x * 131 + c.y, 42)); }
                float3 echelle = (d.taille > 0 ? d.taille : 1) * new float3(d.etire > 0 ? d.etire : 1, 1, 1); f.c.Poser(d.piece, d.ou - f.origine, math.radians(d.cap), echelle, new float2(d.ou.x, d.ou.z) * 0.37f, 0, d.mural, d.pente);
            }
            foreach (var q in carreaux.Values) q.Signer(); return carreaux;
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

        // Les meules d'un champ montent l'une après l'autre avec la moisson, et s'en vont de même dans l'hiver. Une armée qui campe là les a prises.
        void Entasser(float part)
        {
            if (math.abs(part - entassees) < 0.002f) return; entassees = part;
            foreach (var (objet, rang) in meules)
            {
                float p = math.saturate((part * 1.15f - rang) / 0.15f); objet.gameObject.SetActive(p > 0.03f && !(camp != null && camp.Foule(((float3)objet.position).xz))); objet.localScale = new Vector3(math.lerp(0.6f, 1, p), p, math.lerp(0.6f, 1, p));
            }
        }
    }
}
