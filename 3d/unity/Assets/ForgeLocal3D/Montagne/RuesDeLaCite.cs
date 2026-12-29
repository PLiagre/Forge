using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Les rues de la cité. Elle relit les métiers du monde, en fait composer la journée de chacun hors du fil d'affichage, puis montre, à
    // chaque image, où en est chacun. Qui travaille, où, et qui a faim : le monde le dit. L'heure n'est pas la sienne : un jour du monde n'en
    // a pas. Celle des rues court donc à son pas, même quand le temps du monde est suspendu, et sa journée recommence quand elle finit.
    public sealed class RuesDeLaCite : MonoBehaviour
    {
        const float RELECTURE = 3, ENTRE_JOURNEES = 8, ENTRE_PLANS = 15; // secondes entre deux lectures, entre deux compositions : de nouvelles journées, de nouveaux chemins
        public const float FONDU = 0.6f;                                 // secondes pour paraître ou s'effacer
        const float ARRIVEE = 9;                                         // l'heure où l'on entre dans la ville
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);

        public MetiersLus Metiers { get; private set; }     // ce que le monde dit de ses métiers ; nul avant la première lecture
        public PeupleDeLaCite Peuple { get; private set; }  // ceux dont on voit la journée ; nul avant la première composition
        public LieuxDeLaCite Lieux => chemins?.Lieux;
        public FouleDeMontagne Foule { get; private set; }
        public AttelagesDeLaCite Attelages { get; private set; }
        public string Absence { get; private set; }         // pourquoi les rues sont vides, ou ne suivent plus le monde ; nul tant que tout va bien
        public bool Arretee { get; set; }                   // l'heure ne court plus, et chacun paraît d'un coup : une photographie
        public int Dehors { get; private set; }             // combien la rue en montre
        // Vrai quand les gens qu'on voit sont ceux de la ville telle qu'elle est, au dernier métier lu près.
        public bool Prete => Peuple != null && composition == null && version == cite.Version && signature == Signature();
        public float Heure { get => PeupleDeLaCite.LEVER + jour / PeupleDeLaCite.HEURE; set { jour = math.clamp(PeupleDeLaCite.A(value), 0, PeupleDeLaCite.JOUR); Remettre(); } }

        // Quelqu'un tel que la rue le montre : le rang de son étape, l'heure où il ressort, et depuis quand il paraît ou s'efface.
        sealed class Vu { public Personne p; public int k; public float reveil, depuis; public Vector4 chaperon, robe, chausses, cheveux; }

        CiteDeMontagne cite; VilleDeMontagne ville; Itineraires chemins; Func<float2, float> altitude; float jour = PeupleDeLaCite.A(ARRIVEE);
        Task<Lecture<MetiersLus>> lecture; Task<(Itineraires chemins, PeupleDeLaCite peuple)> composition; float prochaine, composee = -1e9f, dressee = -1e9f; int version = -1, versionVoulue; uint signature, signatureVoulue; bool imposes;
        List<Vu> gens = new List<Vu>(); readonly List<Vu> partants = new List<Vu>(); List<FouleDeMontagne.Montre>[] montres; IReadOnlyList<CorpsDeMontagne> corps; IReadOnlyList<IReadOnlyDictionary<string, float>> vitesses; Dictionary<string, CorpsDeMontagne.Geste>[] gestes; readonly Dictionary<string, int> charges = new Dictionary<string, int>();

        public void Suivre(CiteDeMontagne cite, VilleDeMontagne ville)
        {
            this.cite = cite; this.ville = ville; corps = ville.reglages.corps; if (corps == null || !corps.Select(c => c == null ? null : c.id).SequenceEqual(PeupleDeLaCite.CORPS)) throw new InvalidOperationException("les corps des gens manquent aux réglages : les refaire");
            Foule = gameObject.AddComponent<FouleDeMontagne>(); Foule.Preparer(ville.reglages.shaderGens, ville.reglages.shaderAccessoires, corps, ville); for (int k = 0; k < Foule.Charges.Count; k++) charges[Foule.Charges[k]] = k;
            Attelages = gameObject.AddComponent<AttelagesDeLaCite>(); Attelages.Preparer(ville);
            gestes = corps.Select(c => c.liste.ToDictionary(g => g.nom)).ToArray(); vitesses = corps.Select(c => (IReadOnlyDictionary<string, float>)c.liste.ToDictionary(g => g.nom, g => g.vitesse)).ToList(); montres = corps.Select(_ => new List<FouleDeMontagne.Montre>()).ToArray();
        }

        // Recompose sans attendre son tour.
        public void Relire() { prochaine = 0; composee = dressee = -1e9f; }

        // Montre cette ville-là, sans plus relire celle du monde : une photographie.
        public void Imposer(MetiersLus m) { imposes = true; Metiers = m; }

        void Update()
        {
            if (cite == null) return; Lire(); if (Metiers != null && cite.Posee) Composer(); Accueillir(); if (Peuple == null) return;
            if (!Arretee) { jour += Time.unscaledDeltaTime; if (jour >= PeupleDeLaCite.JOUR) { jour -= PeupleDeLaCite.JOUR; Remettre(); } }
            Montrer();
        }

        // ---------- Ce que dit le monde ----------

        void Lire()
        {
            if (imposes) return;
            if (lecture == null) { if (Time.realtimeSinceStartup < prochaine || SaisonDeLaCite.Suspendues && Metiers != null) return; int port = cite.port; long cellule = cite.cellule; lecture = Task.Run(() => { using (var client = new ClientMetiers(port, DELAI)) return client.Lire(cellule); }); return; }
            if (!lecture.IsCompleted) return; var fini = lecture; lecture = null; prochaine = Time.realtimeSinceStartup + RELECTURE; string absence = fini.IsFaulted ? "métiers : " + fini.Exception.GetBaseException().Message : fini.Result.Absence;
            if (absence != null) { Manquer(absence); return; } Absence = null; Metiers = fini.Result.Donnees;
        }
        void Manquer(string cause) { if (Absence == cause) return; Absence = cause; Debug.LogError("RUES : " + cause, this); } // les gens gardent la journée qu'on leur connaît

        // Tout ce dont dépend une journée : les foyers, les ateliers ouverts et leur ouvrage, le pain, la faim, les bras des chantiers.
        uint Signature()
        {
            var m = Metiers; uint h = (uint)m.Logis.Count; void Et(int a, int b, int c, int d) => h = math.hash(new uint4(h, (uint)(a * 31 + b), (uint)c, (uint)d)); int Du(double v, double pas) => (int)Math.Round(v / pas);
            foreach (var a in m.Ateliers) Et(a.Lot, a.Ouvert ? 1 : 0, (int)((a.Renfort * 100 + a.Foyers) * 100 + a.Bras), (int)Math.Ceiling(a.FaitKg / PeupleDeLaCite.CHARGE_KG)); foreach (var b in m.Boutiques) Et(b.Lot, b.Ouverte ? 1 : 0, (int)b.Foyers, 0); foreach (var l in m.Logis) Et(l.Lot, l.Niveau, (int)l.Foyers, (int)l.Malades);
            foreach (var b in m.Biens) if (b.Bien == PeupleDeLaCite.PAIN) Et(Du(b.Couverture, 0.05), 0, 0, 0); Et(Du(m.Vivres.DetteJours, 0.25), m.Vivres.FaimJours > 0 ? 1 : 0, PeupleDeLaCite.Froid(m.Date) ? 1 : 0, 0);
            foreach (var (ouvrage, lot, bras, part, attend, kg) in cite.AuTravail()) { Et(lot, ouvrage.Length, bras, Du(part, 0.05)); Et(attend?.Length ?? 0, 0, (int)Math.Min(PeupleDeLaCite.PLEINE, Math.Ceiling(kg / PeupleDeLaCite.CHARGE_KG)), 0); } return h;
        }

        // De nouveaux chemins si la ville a changé, de nouvelles journées si les métiers ont changé ; jamais trop souvent, pour qu'on ait le
        // temps de suivre quelqu'un.
        void Composer()
        {
            if (composition != null) return; float ici = Time.realtimeSinceStartup; bool plan = version != cite.Version; uint voulue = Signature(); if (!plan && voulue == signature) return;
            if (ici - composee < ENTRE_JOURNEES || plan && ici - dressee < ENTRE_PLANS) return; var metiers = Metiers; var travaux = cite.AuTravail().ToList(); versionVoulue = cite.Version; signatureVoulue = voulue; composee = ici; if (plan) dressee = ici;
            void Embaucher(LieuxDeLaCite l) { foreach (var c in l.Chantiers) { c.bras = 0; c.attend = null; foreach (var (ouvrage, lot, bras, part, attend, kg) in travaux) if (ouvrage == c.ouvrage && lot == c.lot) { c.bras = bras; c.part = part; c.attend = attend; c.attendKg = kg; } } }
            var releve = plan ? cite.Relever() : null; var connus = chemins;
            composition = Task.Run(() => { var ou = releve != null ? releve.Lieux() : connus.Lieux; Embaucher(ou); var i = releve != null ? new Itineraires(ou) : connus; return (i, new PeupleDeLaCite(i, metiers, vitesses)); });
        }

        // Des chantiers finissent : ceux qui y travaillaient s'effacent sans attendre les journées suivantes, même celles qu'on compose déjà.
        readonly HashSet<long> finis = new HashSet<long>();
        public void Debaucher(IEnumerable<long> chantiers)
        {
            finis.UnionWith(chantiers); foreach (var v in gens) if (Debauche(v.p)) { v.depuis = Arretee ? -1e6f : Time.realtimeSinceStartup; partants.Add(v); } gens.RemoveAll(v => Debauche(v.p));
        }
        bool Debauche(Personne p) => p.chantier != null && finis.Contains(p.chantier.identifiant);

        // Ceux dont la journée n'a pas changé la poursuivent ; les autres s'effacent d'où ils étaient et paraissent où ils sont.
        void Accueillir()
        {
            if (composition == null || !composition.IsCompleted) return; var fini = composition; composition = null; if (fini.IsFaulted) { Manquer("les gens : " + fini.Exception.GetBaseException()); version = versionVoulue; signature = signatureVoulue; return; }
            chemins = fini.Result.chemins; altitude = chemins.Lieux.Altitude; Peuple = fini.Result.peuple; version = versionVoulue; signature = signatureVoulue; float ici = Arretee ? -1e6f : Time.realtimeSinceStartup; var avant = gens.ToDictionary(v => v.p.Cle); gens = new List<Vu>(Peuple.Gens.Count);
            foreach (var p in Peuple.Gens)
            {
                if (Debauche(p)) continue; if (avant.TryGetValue(p.Cle, out var v) && v.p.empreinte == p.empreinte) avant.Remove(p.Cle); else v = new Vu { depuis = ici }; v.p = p; Vetir(v); gens.Add(v);
            }
            foreach (var v in avant.Values) { v.depuis = ici; partants.Add(v); } Attelages.Accueillir(Peuple.Charrettes, ici);
        }
        static void Vetir(Vu v)
        {
            var p = v.p; v.chaperon = FouleDeMontagne.Teinte(p.chaperon, p.boue); v.robe = FouleDeMontagne.Teinte(p.robe, p.maigreur); v.chausses = FouleDeMontagne.Teinte(p.chausses, math.frac(p.Cle * 0.61803f)); v.cheveux = FouleDeMontagne.Teinte(p.cheveux, 1, FouleDeMontagne.CHEVEUX_DU_CORPS);
        }

        // ---------- Ce que montre la rue ----------

        void Remettre() { foreach (var v in gens) { v.k = 0; v.reveil = 0; } Attelages.Remettre(); }

        void Montrer()
        {
            float ici = Time.realtimeSinceStartup; foreach (var m in montres) m.Clear(); Dehors = 0;
            foreach (var v in gens) if (jour >= v.reveil && Poser(v, math.saturate((ici - v.depuis) / FONDU))) Dehors++;
            for (int k = partants.Count - 1; k >= 0; k--) { float reste = 1 - (ici - partants[k].depuis) / FONDU; if (reste <= 0 || jour < partants[k].reveil || !Poser(partants[k], reste)) partants.RemoveAt(k); }
            for (int k = 0; k < montres.Length; k++) Foule.Montrer(k, montres[k]); Attelages.Montrer(jour, ici, altitude);
        }

        // Range quelqu'un parmi ceux que l'image montre ; faux s'il est à l'abri d'un toit, et l'on sait alors quand il ressort.
        bool Poser(Vu v, float part)
        {
            var i = PeupleDeLaCite.Voir(v.p, jour, ref v.k); if (!i.dehors) { var j = v.p.journee; int k = v.k + 1; while (k < j.Length && !j[k].dehors) k++; v.reveil = k < j.Length ? j[k].debut : float.MaxValue; return false; }
            var g = gestes[v.p.corps]; var passant = new FouleDeMontagne.Passant { place = new Vector4(i.ou.x, i.ou.y, i.ou.z, i.cap), geste = FouleDeMontagne.Image(g[i.geste], i.temps, v.p.taille), avant = new Vector4(0, 0, 0, 1), chaperon = v.chaperon, robe = v.robe, chausses = v.chausses, cheveux = v.cheveux };
            if (i.gesteAvant != null) passant.avant = FouleDeMontagne.Image(g[i.gesteAvant], i.tempsAvant, i.neuf); passant.cheveux.w = i.presence * part;
            montres[v.p.corps].Add(new FouleDeMontagne.Montre { passant = passant, charge = i.charge == null ? -1 : charges[i.charge] }); return true;
        }

        // ---------- Ce que la souris y montre ----------

        // Quelqu'un par sa clé, où il en est, et ce qu'il fait, dehors ou dedans. Faux si la ville ne le connaît plus.
        public bool Suivre(long cle, out Personne p, out Instant i, out string dit)
        {
            foreach (var v in gens) if (v.p.Cle == cle) { int k = v.k; p = v.p; i = PeupleDeLaCite.Voir(p, jour, ref k); dit = p.journee[k].dit; return true; } p = null; i = default; dit = null; return false;
        }

        public float Taille(Personne p) => corps[p.corps].taille * p.taille; // en mètres

        // Le passant que touche un rayon, à `portee` mètres au plus, ou le meneur de la charrette qu'il touche ; nul s'il n'y en a pas. Celui
        // qu'on voit trop petit pour le viser ne se choisit pas : la maison derrière lui, si. `pixel` : ce que couvre un pixel à un mètre.
        public Personne Viser(Ray rayon, float portee, float pixel)
        {
            Personne vise = null; float3 o = rayon.origin, d = rayon.direction;
            foreach (var v in gens)
            {
                if (jour < v.reveil) continue; int k = v.k; var i = PeupleDeLaCite.Voir(v.p, jour, ref k); if (!i.dehors) continue; float h = Taille(v.p); float3 q = i.ou - o; float loin = math.dot(q, d); if (loin <= 0 || loin > portee + 1 || h < 12 * pixel * loin) continue;
                // De ses pieds à sa tête, le point le plus proche du rayon.
                float ecart = float.MaxValue, a = 0; for (int n = 0; n <= 6; n++) { float3 r = q + new float3(0, h * n / 6, 0); float s = math.dot(r, d), e = math.length(r - d * s); if (e < ecart) { ecart = e; a = s; } }
                if (ecart < math.max(0.32f, 5 * pixel * loin) && a < portee) { portee = a; vise = v.p; }
            }
            return Attelages.Viser(rayon, ref portee, pixel) ?? vise;
        }

        // Ceux d'une maison que la rue montre, et ce qu'ils y font.
        public IEnumerable<(Personne p, string dit)> DehorsDe(int lot) { foreach (var v in gens) if (v.p.lot == lot && jour >= v.reveil) { int k = v.k; var i = PeupleDeLaCite.Voir(v.p, jour, ref k); if (i.dehors) yield return (v.p, i.dit); } }
    }
}
