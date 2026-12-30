using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // La cité qui change. Elle relit `/cite` et rejoint ce que le monde en dit : un chantier s'ouvre, monte d'étape en étape, puis cède
    // sa place à ce qu'il a bâti. Les parts, les tas et les bras viennent du monde ; ici on montre jusqu'où chaque étape est montée,
    // sans sauter d'un jour à l'autre. Seul ce qui a changé se refait.
    public sealed partial class CiteDeMontagne
    {
        // Les étapes d'un chantier, dans l'ordre où le monde les sert.
        public static readonly string[] ETAPES = { "fondations", "charpente", "echafaudage", "murs", "toit" };
        const int FONDATIONS = 0, CHARPENTE = 1, ECHAFAUDAGE = 2, MURS = 3, TOIT = 4;
        const float RELECTURE = 0.6f, RIEN = -1e5f;
        public const float SOL_D_UN_PAN = 10, RECUL_DES_TAS = 7.5f; // au pied d'un mur neuf : ce que les ouvriers foulent, et où attendent ses matières, qu'on passe entre elles et l'échafaudage
        const float BOIS_PAR_TAS = 1500, PIERRE_PAR_TAS = 3000; // les kilos d'un tas de `chantier.py`

        // Un chantier dans le décor : ce que le monde en dit, et ce qu'on en a dressé.
        sealed class Ouvert
        {
            public ChantierLu lu; public bool acheve, tombe, brule; // tombé : ce qu'il remplace est à terre ; brûlé : il a péri avec la maison qu'il changeait
            public (string, int, int, bool, int, bool)? cle;
            public readonly float[] monte = new float[ETAPES.Length]; public bool aMonter = true; // la part montée de chaque étape, telle qu'on la voit
            public (string etape, int tas) vu; // l'étape et les tas que connaissent ses ouvriers
            public readonly List<(Batiment b, Func<float[], Vector4> hauteurs)> montants = new List<(Batiment, Func<float[], Vector4>)>();
            public List<(float2 ou, float cap, bool pierre)> places; public readonly List<(Batiment b, bool pierre)> tas = new List<(Batiment, bool)>(); public readonly List<Batiment> outils = new List<Batiment>();
            public readonly List<(Batiment b, float2 mur, float2 bois)> echafaudages = new List<(Batiment, float2, float2)>(); public readonly List<Batiment> murs = new List<Batiment>(); // les siens, d'où à où monte le mur que chacun sert, d'où à où il monte lui-même ; les pièces d'un ouvrage de pierre
            public readonly List<Batiment> pleins = new List<Batiment>(); // ceux que le regard ne traverse plus une fois montés
            public readonly List<ReliefDuSite.Aire> aires = new List<ReliefDuSite.Aire>(); public readonly List<Transform> tetes = new List<Transform>(); public float tour;
            public (string, int) Cle => (lu.Ouvrage, lu.Lot);
            public bool SurUnLot => lu.Ouvrage == ClientCite.MAISON; // une maison, ou un puits
            public bool Maison => SurUnLot && lu.Usage != ClientCite.PUITS;
            public float Voulu(int etape) => acheve ? 1 : (float)lu.Etapes[etape].Monte;
            public bool Rejoint { get { if (brule) return true; for (int e = 0; e < monte.Length; e++) if (math.abs(monte[e] - Voulu(e)) > 1e-3f) return false; return true; } }
        }
        readonly SortedDictionary<(string, int), Ouvert> ouverts = new SortedDictionary<(string, int), Ouvert>();
        readonly Dictionary<int, Batiment> piquets = new Dictionary<int, Batiment>(); // le tracé d'une maison à venir, par lot

        Task<Lecture<CiteLue>> relecture; float prochaine; bool accordee = true;
        public bool Accordee => Batie && accordee && relecture == null && ouverts.Values.All(o => o.Rejoint); // le décor montre la dernière cité lue
        public IEnumerable<ChantierLu> Chantiers => ouverts.Values.Select(o => o.lu);
        // Peint les maisons du mot qu'une vue du plan dit de chacune : son rang, par lot, ou −1. Nul : elles reprennent leurs matières.
        public void Peindre(Func<int, int> mots) { foreach (var m in Maisons) ville.Peindre(m.Value, mots == null ? -1 : mots(m.Key)); }
        public event Action Change; // un lot s'est pris, une maison s'est élevée, une étape s'est achevée

        // Relit la cité sans attendre : un geste vient d'être déposé.
        public void Relire() => prochaine = 0;

        void Suivre()
        {
            if (SaisonDeLaCite.Suspendues || !accordee) return;
            if (relecture == null) { if (Time.realtimeSinceStartup < prochaine) return; int p = port; long c = cellule; relecture = Task.Run(() => { using (var client = new ClientCite(p, DELAI)) return client.Lire(c); }); return; }
            if (!relecture.IsCompleted) return;
            var fini = relecture; relecture = null; prochaine = Time.realtimeSinceStartup + RELECTURE; string absence = fini.IsFaulted ? "cité : " + fini.Exception.GetBaseException().Message : fini.Result.Absence;
            if (absence != null) { if (Absence != absence) Manquer(absence); return; } // le décor reste tel qu'on l'a lu, et la cité dit pourquoi
            Absence = null; Rejoindre(fini.Result.Donnees);
        }

        // Rejoint cette cité-là. Faux tant que le décor rejoint la précédente.
        public bool Rejoindre(CiteLue neuve) { if (!Batie || !accordee) return false; accordee = false; StartCoroutine(Surveiller(Accorder(neuve, false))); return true; }

        // `dAvance` : la cité se dresse, ses chantiers paraissent là où ils en sont.
        IEnumerator Accorder(CiteLue neuve, bool dAvance)
        {
            foreach (var c in neuve.Chantiers) if (c.Etapes.Count != ETAPES.Length || c.Etapes.Where((e, k) => e.Nom != ETAPES[k]).Any()) throw new InvalidOperationException("chantier " + c.Identifiant + " : étapes inconnues du décor : " + string.Join(", ", c.Etapes.Select(e => e.Nom)));
            var derniere = Etat; Etat = neuve; bool promis = dAvance || !derniere.Promis.SequenceEqual(neuve.Promis);
            foreach (var o in ouverts.Values) { var c = neuve.Chantiers.Find(x => x.Identifiant == o.lu.Identifiant); if (c != null) o.lu = c; else { o.acheve = true; o.brule = o.SurUnLot && neuve.Ruines.Exists(r => r.Lot == o.lu.Lot); } }
            // Ce qui est achevé monte jusqu'au faîte avant de céder sa place.
            while (ouverts.Values.Any(o => o.acheve && !o.Rejoint)) yield return null;

            var finis = ouverts.Values.Where(o => o.acheve).ToList(); foreach (var o in finis) { ouverts.Remove(o.Cle); if (o.Maison) leves.Remove(o.lu.Lot); }
            // Ceux qui y travaillaient s'en vont avant que l'échafaudage ne tombe sous eux.
            if (finis.Count > 0 && Rues != null) { Rues.Debaucher(finis.Select(o => o.lu.Identifiant)); for (float partis = Time.realtimeSinceStartup + RuesDeLaCite.FONDU; Time.realtimeSinceStartup < partis;) yield return null; }
            var zones = new List<Rect>(); foreach (var o in finis) foreach (var a in o.aires) zones.Add(Autour(a));
            bool neufs = AccorderLesRuines(neuve, zones); foreach (var s in Enfricher()) { zones.Add(Autour(s.Aire)); neufs = true; } // une friche s'en va dès qu'une maison est promise à sa parcelle
            foreach (var m in neuve.Maisons)
            {
                if (ouverts.TryGetValue((ClientCite.MAISON, m.Lot), out var o) && o.tombe || debout.TryGetValue(m.Lot, out var d) && d.Usage == m.Usage && d.Niveau == m.Niveau) continue;
                debout[m.Lot] = Bati(m.Lot, m.Usage, m.Niveau, m.Etages); neufs = true;
            }
            foreach (var c in neuve.Chantiers)
            {
                if (ouverts.ContainsKey((c.Ouvrage, c.Lot))) continue;
                var o = new Ouvert { lu = c }; ouverts.Add(o.Cle, o); neufs = true; if (o.Maison) leves[c.Lot] = Bati(c.Lot, c.Usage, c.Vers, c.Etages);
                if (dAvance) for (int e = 0; e < o.monte.Length; e++) o.monte[e] = o.Voulu(e);
            }
            // Ce qu'un chantier remplace tombe quand la charpente commence ; d'ici là, on y vit. Les vieux murs du bourg tiennent jusqu'au
            // bout : ils ne gênent pas les nouveaux.
            var tombes = ouverts.Values.Where(o => !o.tombe && (o.lu.Etapes[CHARPENTE].Part > 0 && o.lu.Ouvrage != ClientCite.ENCEINTE || o.Maison && !debout.ContainsKey(o.lu.Lot))).ToList();
            foreach (var o in tombes) { o.tombe = true; if (o.Maison) debout.Remove(o.lu.Lot); }
            // Un pan tombe avant qu'un chantier ne le relève, et se relève quand il s'en va.
            bool blesses = neuve.Enceinte == EtapeDeLEnceinte && AccorderLesPlaies(neuve), change = neufs || finis.Count + tombes.Count > 0 || neuve.Forteresse != EtapeDeLaForteresse || neuve.Enceinte != EtapeDeLEnceinte;

            if (change)
            {
                Recenser();
                foreach (var q in brulees.Values.Where(q => q.restes == null).ToList()) { Incendier(q, dAvance); Oter(q.lot.Rang); yield return null; }
                foreach (var o in ouverts.Values.Where(o => o.places == null)) { Fouler(o); foreach (var a in o.aires) zones.Add(Autour(a)); }
                foreach (var z in zones) { var q = ReliefDuSite.Zone(releve, z.min, z.max); ReliefDuSite.Retoucher(ref releve, Site, Batis(), Travailles(), q); ville.Sol.Retoucher(releve, q); yield return null; }
                // Une maison se relève si son état a changé, ou celui d'une voisine. La nouvelle est là avant que l'ancienne ne parte.
                foreach (var l in Batis())
                {
                    var cle = Cle(l); if (cles.TryGetValue(l.Rang, out var avant) && avant.Equals(cle)) continue;
                    var b = Maison(l); Oter(l.Rang); Maisons[l.Rang] = b; cles[l.Rang] = cle; foreach (var o in finis) if (o.Maison && o.lu.Lot == l.Rang) Fermer(o); yield return null;
                }
                foreach (var o in ouverts.Values.Where(o => o.Maison && o.tombe).ToList())
                {
                    var cle = Cle(leves[o.lu.Lot]); if (o.cle.HasValue && o.cle.Value.Equals(cle)) continue;
                    foreach (var (b, _) in o.montants) ville.Retirer(b); o.montants.Clear(); o.cle = cle; LeverUneMaison(o, leves[o.lu.Lot]); Oter(o.lu.Lot); foreach (var f in finis) if (f.Cle == o.Cle) Fermer(f); yield return null;
                }
                foreach (var (ouvrage, etape, pieces) in new[] { (ClientCite.FORTERESSE, neuve.Forteresse, chateau), (ClientCite.ENCEINTE, neuve.Enceinte, enceinte) })
                {
                    bool fort = ouvrage == ClientCite.FORTERESSE; if (etape == (fort ? EtapeDeLaForteresse : EtapeDeLEnceinte)) continue;
                    var releves = new List<(int, Batiment)>(); if (!fort) Abattre(); foreach (var p in fort ? Forteresse(etape, debout: true) : Murailles(etape, debout: true)) { p.b.objet.SetActive(false); releves.Add(p); yield return null; }
                    foreach (var (_, b) in pieces) ville.Retirer(b); pieces.Clear(); foreach (var (_, b) in releves) b.objet.SetActive(true); pieces.AddRange(releves); if (fort) EtapeDeLaForteresse = etape; else EtapeDeLEnceinte = etape; blesses |= AccorderLesPlaies(neuve);
                    foreach (var o in finis) if (o.lu.Ouvrage == ouvrage) Fermer(o);
                }
                foreach (var o in ouverts.Values.Where(o => !o.SurUnLot && o.montants.Count == 0).ToList()) for (var l = LeverUnOuvrage(o); l.MoveNext();) yield return null;
                foreach (var o in ouverts.Values.Where(o => o.SurUnLot && !o.Maison && o.montants.Count == 0)) LeverUnPuits(o);
                PoserLesPuits();
                if (tombes.Any(o => o.lu.Ouvrage == ClientCite.FORTERESSE)) foreach (var p in chateau.Where(p => Site.Ouvrages[p.rang].JusquA == EtapeDeLaForteresse).ToList()) { ville.Retirer(p.b); chateau.Remove(p); }
            }
            foreach (var o in finis) Fermer(o); Defricher(); for (var s = Assieger(); s.MoveNext();) yield return s.Current;
            if (change || promis) Jalonner();
            if (change && !dAvance || ouverts.Count > 0 && dAvance)
            {
                for (var m = Meubler(); m.MoveNext();) yield return null;
                if (!dAvance) ville.RefaireLeCiel(Cadrage.CoinDuCiel, Cadrage.CoteDuCiel, 4096);
            }
            else if (blesses && !dAvance) ville.RefaireLeCiel(Cadrage.CoinDuCiel, Cadrage.CoteDuCiel, 4096);
            bool autrement = change | blesses; foreach (var o in ouverts.Values) { Approvisionner(o); autrement |= Bouge(o); } if (autrement) Version++;
            accordee = true; if (change || promis || blesses) Change?.Invoke();
        }

        void Oter(int rang) { if (!Maisons.TryGetValue(rang, out var b)) return; ville.Retirer(b); Maisons.Remove(rang); cles.Remove(rang); }
        void Fermer(Ouvert o) { foreach (var (b, _) in o.montants) ville.Retirer(b); foreach (var (b, _) in o.tas) ville.Retirer(b); foreach (var b in o.outils) ville.Retirer(b); o.montants.Clear(); o.pleins.Clear(); o.tas.Clear(); o.outils.Clear(); o.tetes.Clear(); o.echafaudages.Clear(); o.murs.Clear(); }

        // ---------- Ce qui monte ----------

        // Chaque part montée glisse vers celle que le monde sert, plus vite quand elle en est loin ; une grue tourne tant qu'on y travaille.
        void Monter(float duree)
        {
            foreach (var o in ouverts.Values)
            {
                bool bouge = o.aMonter; o.aMonter = false;
                for (int e = 0; e < o.monte.Length; e++) { float v = o.Voulu(e), ecart = math.abs(v - o.monte[e]); if (ecart == 0) continue; o.monte[e] = Mathf.MoveTowards(o.monte[e], v, duree * math.max(0.3f, ecart * 2.2f)); bouge = true; }
                if (bouge) foreach (var (b, hauteurs) in o.montants) { var h = hauteurs(o.monte); ville.Monter(b, h); if (o.pleins.Contains(b)) b.aJour = h.x < b.objet.transform.position.y + 1.7f; }
                if (bouge && o.lu.Ouvrage == ClientCite.REPARATION && !o.acheve) Ramasser(o.monte[FONDATIONS]);
                if (o.lu.Bras > 0 && !o.acheve) o.tour += duree; for (int k = 0; k < o.tetes.Count; k++) o.tetes[k].localRotation = Quaternion.Euler(0, 75 * math.sin(o.tour * 0.16f + k * 2.1f), 0);
            }
        }

        Batiment Montant(Ouvert o, Batiment b, Func<float[], Vector4> hauteurs) { b.ouvrage = o.lu.Ouvrage; b.lot = o.lu.Lot; b.aJour = true; ville.MettreEnChantier(b); o.montants.Add((b, hauteurs)); o.aMonter = true; return b; }

        // Une maison qui monte : ses fondations, ses bois, l'échafaudage, ses murs, son toit. Elle est déjà celle qu'elle sera.
        void LeverUneMaison(Ouvert o, LotDuSite l)
        {
            var f = Fiche(l, l.Niveau, voisins, Sol, ATerre, enseignes); var m = CompositionDeMaison.Composer(ville.Kit, f); var parts = CompositionDeMaison.Demonter(ville.Kit, f, m); var ou = new Vector3(l.A.x, Seuil(l, Sol), l.A.y); float lacet = Lacet(P(l.Vers)), y = ou.y, mur = y + m.hauteurDuMur, faite = y + m.hauteurDuFaite + 0.5f, pied = y + math.cmin(f.sol) - 0.4f;
            float Murs(float[] p) => p[MURS] > 0 ? math.lerp(y + 0.35f, faite, p[MURS]) : p[FONDATIONS] > 0 ? math.lerp(pied, y + 0.35f, p[FONDATIONS]) : RIEN;
            float Bois(float[] p) => p[CHARPENTE] > 0 ? math.lerp(y - 0.2f, faite, p[CHARPENTE]) : RIEN;
            float Toit(float[] p) => p[TOIT] > 0 ? math.lerp(mur - 1.1f, faite + 1.6f, p[TOIT]) : RIEN;
            string nom = "Chantier " + l.Rang; Batiment Part(MaisonComposee q, string quoi) => ville.Elever(q, f.sol, ou, lacet, nom + " " + quoi, true);
            Montant(o, Part(parts.ossature, "ossature"), p => Egale(Bois(p)));
            if (parts.pans.poses.Count > 0) o.pleins.Add(Montant(o, Part(parts.pans, "pans"), p => new Vector4(Murs(p), Bois(p), Murs(p), 0)));
            if (parts.murs.poses.Count > 0) o.pleins.Add(Montant(o, Part(parts.murs, "murs"), p => Egale(Murs(p))));
            Montant(o, Part(parts.couverture, "couverture"), p => Egale(Toit(p)));

            var c = Echafaudage(ville.Kit, l.Rang, f, m, ou, lacet, Sol); var bois = ville.Elever(c, f.sol, ou, lacet, nom + " échafaudage", true); o.echafaudages.Clear(); o.echafaudages.Add((bois, new float2(y + 0.35f, faite), new float2(pied, mur + 0.3f)));
            Montant(o, bois, p => Egale(p[ECHAFAUDAGE] > 0 ? math.lerp(pied, mur + 0.3f, p[ECHAFAUDAGE]) : RIEN));
        }
        // L'échafaudage d'une maison, devant sa façade la plus avancée, et côté cour si rien ne s'y adosse.
        public static MaisonComposee Echafaudage(KitCharge kit, int rang, FicheDeMaison f, MaisonComposee m, Vector3 ou, float lacet, Func<float, float, float> sol)
        {
            var c = new Ouvrages.Composeur(kit, Graine(rang, 51), 2); var tour = Quaternion.Euler(0, lacet, 0); float avance = m.emprise.y - 0.06f; float Terrain(float3 q) { Vector3 p = ou + tour * (Vector3)q; return sol(p.x, p.z) - ou.y; }
            Ouvrages.Echafauder(c, new float3(0, 0, avance), 0, f.largeur, _ => m.hauteurDuMur - 0.25f, Terrain);
            if (!CompositionDeMaison.Adossee(kit, m, f.profondeur)) Ouvrages.Echafauder(c, new float3(f.largeur, 0, f.profondeur + 0.06f), math.PI, f.largeur, _ => m.hauteurDuMur - 0.25f, Terrain);
            return c.Finir(new float4(0, avance - 1.3f, f.largeur, f.profondeur + 1.3f), m.hauteurDuMur, m.hauteurDuMur + 0.2f);
        }
        static Vector4 Egale(float h) => new Vector4(h, h, h, 0);

        // Un ouvrage de pierre qui monte : ses murs pleins, l'échafaudage qui les entoure, puis ses toits et ses portes.
        IEnumerator LeverUnOuvrage(Ouvert o)
        {
            bool fort = o.lu.Ouvrage == ClientCite.FORTERESSE, repare = o.lu.Ouvrage == ClientCite.REPARATION; var pieces = new List<(int rang, Batiment b)>(); foreach (var p in repare ? Remontees() : fort ? Forteresse(o.lu.Vers, true) : Murailles(o.lu.Vers, true)) { ville.MettreEnChantier(p.b); pieces.Add(p); yield return null; }
            // Un échafaudage ne traverse ni un mur ni un bâtiment, debout ou à venir ; celui d'une brèche longe les moignons qu'il relie.
            var obstacles = pieces.Concat(fort ? chateau : enceinte).Where(p => p.b.objet.activeSelf && !(repare && pans.Exists(q => q.Perce && q.mur == p.b))).Select(p => (p.b, inverse: Matrix4x4.TRS(p.b.objet.transform.position, p.b.objet.transform.rotation, p.b.objet.transform.localScale).inverse, e: p.b.maison.emprise)).ToList();
            foreach (var (rang, b) in pieces)
            {
                var t = b.objet.transform; var m = b.maison; var bornes = b.rendus[0].bounds; float y = t.position.y, bas = float.MaxValue, haut = float.MinValue; bool pan = m.emprise.w == Ouvrages.EPAISSEUR, rond = m.emprise.x < 0 && m.emprise.x == m.emprise.y;
                float longueur = m.emprise.z * t.localScale.x; for (int k = 0; k <= 8; k++) { Vector3 q = t.TransformPoint(new Vector3(math.lerp(m.emprise.x, m.emprise.z, k / 8f), 0, (m.emprise.y + m.emprise.w) / 2)); bas = math.min(bas, Sol(q.x, q.z)); haut = math.max(haut, Sol(q.x, q.z)); }
                float assise = (bas + haut) / 2 + 0.7f, mur = pan ? bornes.max.y : y + m.hauteurDuMur + 2.6f, faite = math.max(mur, bornes.max.y) + 0.3f; bas -= 0.6f;
                if (repare) assise = bas; // une seule étape, de la première assise au parapet
                float Murs(float[] p) => repare ? math.lerp(bas, mur, p[FONDATIONS]) : p[MURS] > 0 ? math.lerp(assise, mur, p[MURS]) : p[FONDATIONS] > 0 ? math.lerp(bas, assise, p[FONDATIONS]) : RIEN;
                float Toit(float[] p) => repare ? Murs(p) : p[TOIT] > 0 ? math.lerp(assise, faite, p[TOIT]) : RIEN;
                Montant(o, b, p => new Vector4(Murs(p), Toit(p), Toit(p), 1)); o.murs.Add(b); o.pleins.Add(b);

                var c = new Ouvrages.Composeur(ville.Kit, Graine(rang, 52), 2); float Terrain(float3 q) { Vector3 p = t.position + t.rotation * (Vector3)q; return Sol(p.x, p.z) - y; }
                bool Gene(float3 q)
                {
                    Vector3 p = t.position + t.rotation * (Vector3)q; foreach (var (autre, inverse, e) in obstacles) { if (autre == b) continue; Vector3 r = inverse.MultiplyPoint3x4(p); if (r.x > e.x - 0.7f && r.x < e.z + 0.7f && r.z > e.y - 0.7f && r.z < e.w + 0.7f) return true; }
                    return false;
                }
                // Contre un pan de mur, l'échafaudage est dedans, à hauteur du chemin de ronde.
                if (pan) { var hauts = new float[(int)math.round(m.emprise.z / Ouvrages.COURTINE)]; foreach (var p in m.poses) hauts[math.clamp((int)math.round(p.ou.x / Ouvrages.COURTINE), 0, hauts.Length - 1)] = p.ou.y; Ouvrages.Echafauder(c, new float3(longueur, 0, Ouvrages.EPAISSEUR + 0.06f), math.PI, longueur, d => hauts[math.clamp((int)((longueur - d) / longueur * hauts.Length), 0, hauts.Length - 1)] + Ouvrages.CHEMIN + 0.1f, Terrain, Gene); }
                else Ouvrages.EchafauderAutour(c, m, rond, m.hauteurDuMur + 0.1f, Terrain, Gene);
                if (c.m.poses.Count > 0) { float pied = bas; var bois = ville.Elever(c.Finir(m.emprise + new float4(-1.3f, -1.3f, 1.3f, 1.3f), m.hauteurDuMur, m.hauteurDuMur + 0.2f), new float4(-1), t.position, t.eulerAngles.y, b.objet.name + " échafaudage", true); o.echafaudages.Add((bois, new float2(assise, mur), new float2(pied, mur + 0.4f))); Montant(o, bois, p => Egale(repare ? math.lerp(pied, mur + 0.4f, math.saturate(0.25f + 1.5f * p[FONDATIONS])) : p[ECHAFAUDAGE] > 0 ? math.lerp(pied, mur + 0.4f, p[ECHAFAUDAGE]) : RIEN)); }
                yield return null;
            }
        }

        // ---------- Autour d'un chantier ----------

        // Les sols que des hommes travaillent : le carreau de la carrière, ce que chaque quartier foule ou bêche dans ses terrains vides et
        // ses parcelles libres, et le tour de chaque chantier. Ce qu'un feu a brûlé, jusqu'à ce qu'une maison s'y relève. Et ce que foule une armée.
        List<ReliefDuSite.Aire> Travailles() { var l = new List<ReliefDuSite.Aire>(); if (Site.Carriere is CarriereDuSite c) { math.sincos(math.radians(c.Cap), out float s, out float co); float2 x = new float2(co, -s), z = new float2(s, co); l.Add(new ReliefDuSite.Aire { coin = P(c.Milieu) - x * (c.Largeur / 2) - z * (c.Profondeur / 2), sens = x, largeur = c.Largeur, fond = c.Profondeur, passage = 0.75f, niveau = c.Niveau, entaille = true }); } l.AddRange(scenes.Scenes.Concat(Friches).SelectMany(q => q.Aires)); foreach (var o in ouverts.Values) l.AddRange(o.aires); foreach (var q in brulees.Values) l.Add(q.aire); if (camp != null) l.AddRange(camp.Aires); return l; }
        static Rect Autour(ReliefDuSite.Aire a) { float2 v = new float2(-a.sens.y, a.sens.x), p = a.coin + a.sens * a.largeur, q = a.coin + v * a.fond, r = p + v * a.fond, bas = math.min(math.min(a.coin, p), math.min(q, r)) - 7, haut = math.max(math.max(a.coin, p), math.max(q, r)) + 7; return Rect.MinMaxRect(bas.x, bas.y, haut.x, haut.y); }

        void Fouler(Ouvert o)
        {
            void Aire(float2 coin, float2 sens, float largeur, float fond) => o.aires.Add(new ReliefDuSite.Aire { coin = coin, sens = sens, largeur = largeur, fond = fond, passage = 0.8f });
            o.aires.Clear();
            if (o.Maison) { o.aires.Add(AireDUneMaison(Site.Lots[o.lu.Lot])); return; }
            if (o.SurUnLot) { o.aires.Add(AireDUnPuits(Site.Lots[o.lu.Lot])); return; }
            if (o.lu.Ouvrage == ClientCite.ENCEINTE || o.lu.Ouvrage == ClientCite.REPARATION) { foreach (var (a, b) in o.lu.Ouvrage == ClientCite.REPARATION ? Breches() : PansNeufs(Site, o.lu.Vers)) Aire(a, math.normalize(b - a), math.distance(a, b), SOL_D_UN_PAN); return; }
            foreach (var g in Site.Ouvrages.Where(g => g.Etape == o.lu.Vers))
                if (g.Points != null) for (int k = 0; k + 1 < g.Points.Length; k++) Aire(P(g.Points[k]), math.normalize(P(g.Points[k + 1]) - P(g.Points[k])), Vector2.Distance(g.Points[k], g.Points[k + 1]), 6);
                else { math.sincos(math.radians(g.Cap), out float s, out float c); float2 x = new float2(c, -s), z = new float2(s, c); float w = math.max(9, g.Travees * KitDeMontagne.TRAVEE + 6), d = g.Sorte == "logis" ? 13.5f : g.Sorte == "chapelle" ? g.Travees * 3 + 6 : w; Aire(P(g.Milieu) - x * (w / 2) - z * (d / 2), x, w, d); }
        }

        // Le tour d'une maison qui monte : sa rue, son sol et sa cour.
        public static ReliefDuSite.Aire AireDUneMaison(LotDuSite l) { float2 u = P(l.Vers), v = P(l.VersLeFond); return new ReliefDuSite.Aire { coin = P(l.A) - u * 0.6f - v * 2.6f, sens = u, largeur = l.Largeur + 1.2f, fond = 2.6f + math.min(l.Fond, l.Profondeur + 6), passage = 0.8f }; }

        // Les pans de l'enceinte que cette étape ajoute.
        public static IEnumerable<(float2 a, float2 b)> PansNeufs(SiteLu site, int etape)
        {
            var c = site.Enceintes[etape - 1].Contour; var avant = etape > 1 ? site.Enceintes[etape - 2].Contour : new Vector2[0];
            for (int i = 0; i + 1 < c.Length; i++) { int k = Array.IndexOf(avant, c[i]); if (k < 0 || k + 1 >= avant.Length || avant[k + 1] != c[i + 1]) yield return (P(c[i]), P(c[i + 1])); }
        }

        // Choisit une fois la place des tas, des chevalets et de la grue d'un chantier, puis les y garde : rien d'autre ne s'y range.
        void Installer(Ouvert o, RangementDeLaCite rangement)
        {
            if (o.places == null)
            {
                o.places = new List<(float2, float, bool)>(); var l = o.SurUnLot ? Site.Lots[o.lu.Lot] : null; float echelle = o.SurUnLot ? 1 : 1.6f; uint g = Graine(o.lu.Lot, 53); int objets = 0;
                bool Prendre(float2 ou, float r) { if (!rangement.Tient(ou, r, l, true)) return false; rangement.Reserver(ou, r); return true; }
                Batiment Outil(string piece, float2 ou, float cap, float taille) { var b = ville.Disposer(piece, new Vector3(ou.x, Sol(ou), ou.y), cap, g + (uint)objets++, taille); b.passager = true; b.ouvrage = o.lu.Ouvrage; b.lot = o.lu.Lot; o.outils.Add(b); return b; }
                void Grue(float2 ou, float cap, float taille) { Outil("grue_pied", ou, cap, taille); o.tetes.Add(Outil("grue_tete", ou, cap, taille).objet.transform); }
                foreach (var (ou, cap) in Places(o, l))
                {
                    if (o.places.Count >= (o.Maison ? 5 : o.SurUnLot ? 3 : 18)) break;
                    if (!o.SurUnLot && o.tetes.Count < (o.lu.Ouvrage == ClientCite.ENCEINTE ? 3 : o.lu.Ouvrage == ClientCite.REPARATION ? 1 : 2) && o.places.Count == o.tetes.Count * 7) { if (Prendre(ou, 3.4f)) Grue(ou, cap, 1.55f); continue; }
                    if (o.outils.Count(b => b.objet.name == "chevalets") < (o.SurUnLot ? 1 : 3) && o.places.Count % 6 == 1 && Prendre(ou, 1.3f)) { Outil("chevalets", ou, cap, 1); continue; }
                    if (Prendre(ou, 1.25f * echelle)) o.places.Add((ou, cap, o.places.Count % 2 == 1));
                }
                int n = 0; foreach (var (ou, cap, pierre) in o.places) { var b = ville.Disposer(pierre ? "blocs" : n % 4 == 0 ? "grumes" : "equarris", new Vector3(ou.x, Sol(ou) - 0.03f, ou.y), cap, g + (uint)n++, echelle); b.passager = true; b.ouvrage = o.lu.Ouvrage; b.lot = o.lu.Lot; b.objet.SetActive(false); o.tas.Add((b, pierre)); }
                return;
            }
            foreach (var (ou, _, _) in o.places) rangement.Reserver(ou, 1.25f * (o.SurUnLot ? 1 : 1.6f)); foreach (var b in o.outils) rangement.Reserver(P(new Vector2(b.objet.transform.position.x, b.objet.transform.position.z)), b.objet.name == "chevalets" ? 1.3f : 3.4f);
        }

        // Où peuvent attendre les matières : dans la cour d'une maison, puis dans sa rue ; au pied des murs neufs, du côté de la ville.
        IEnumerable<(float2 ou, float cap)> Places(Ouvert o, LotDuSite l)
        {
            if (o.SurUnLot)
            {
                float2 a = P(l.A), u = P(l.Vers), v = P(l.VersLeFond); float cap = Lacet(u);
                if (!o.Maison) { var puits = P(PuitsDuLot(l).Milieu); foreach (var q in new[] { new float2(-3.4f, 1.2f), new float2(3.4f, 1.2f), new float2(0, 4), new float2(-3.2f, 4.2f), new float2(3.2f, 4.2f) }) yield return (puits + u * q.x + v * q.y, cap); yield break; }
                for (float x = math.min(1.9f, l.Largeur / 2); x <= math.max(l.Largeur - 1.8f, l.Largeur / 2); x += 3.7f) yield return (a + u * x - v * 2.35f, cap);
                for (float z = l.Profondeur + 2.7f; z < l.Fond - 0.9f && z < l.Profondeur + 12; z += 2.3f) for (float x = math.min(1.9f, l.Largeur / 2); x <= math.max(l.Largeur - 1.8f, l.Largeur / 2); x += 3.7f) yield return (a + u * x + v * z, cap);
                yield break;
            }
            var lieux = new List<(float2 ou, float cap)>();
            void Le(float2 a, float2 b, float loin) { float2 d = math.normalize(b - a), dedans = new float2(-d.y, d.x); float long_ = math.distance(a, b); for (float s = 6; s < long_ - 4; s += 6) lieux.Add((a + d * s + dedans * loin, Lacet(d))); }
            bool auxMurs = o.lu.Ouvrage == ClientCite.ENCEINTE || o.lu.Ouvrage == ClientCite.REPARATION; if (auxMurs) foreach (var (a, b) in o.lu.Ouvrage == ClientCite.REPARATION ? Breches() : PansNeufs(Site, o.lu.Vers)) Le(a, b, RECUL_DES_TAS);
            else
                foreach (var g in Site.Ouvrages.Where(g => g.Etape == o.lu.Vers))
                    if (g.Points != null) for (int k = 0; k + 1 < g.Points.Length; k++) Le(P(g.Points[k]), P(g.Points[k + 1]), 6);
                    else for (int k = 0; k < 8; k++) { math.sincos(k * math.PI / 4 + math.radians(g.Cap), out float s, out float c); float r = 5.5f + g.Travees * KitDeMontagne.TRAVEE * 0.62f; lieux.Add((P(g.Milieu) + new float2(s, c) * r, math.degrees(k * math.PI / 4) + g.Cap)); }
            // Un pas premier avec leur nombre les répand tout le long de l'ouvrage au lieu de les entasser à son début.
            int pas = math.max(1, (int)(lieux.Count * 0.382f)); while (lieux.Count > 1 && Pgcd(pas, lieux.Count) != 1) pas++;
            for (int k = 0, i = 0; k < lieux.Count; k++, i = (i + pas) % lieux.Count) if (auxMurs || DansLaCour(lieux[i].ou)) yield return lieux[i];
        }
        static int Pgcd(int a, int b) => b == 0 ? a : Pgcd(b, a % b);

        // Sur la terrasse du château, et hors de tout ouvrage qui s'y tient ou y montera.
        bool DansLaCour(float2 p)
        {
            if (math.abs(Sol(p) - Site.NiveauDeLaForteresse) > 0.6f) return false;
            foreach (var g in Site.Ouvrages) { if (g.Points != null) continue; math.sincos(math.radians(g.Cap), out float s, out float c); float2 q = p - P(g.Milieu), r = math.abs(new float2(q.x * c - q.y * s, q.x * s + q.y * c)); float w = math.max(3.4f, g.Travees * KitDeMontagne.TRAVEE / 2), d = g.Sorte == "logis" ? 3.75f : g.Sorte == "chapelle" ? g.Travees * 1.5f + 1.5f : w; if (r.x < w + 2.4f && r.y < d + 2.4f) return false; }
            return true;
        }

        // Autant de tas que le monde a de matières sur place.
        void Approvisionner(Ouvert o)
        {
            float parTas = o.SurUnLot ? 1 : 4; int bois = Mathf.CeilToInt((float)o.lu.BoisSurPlaceKg / (BOIS_PAR_TAS * parTas) - 0.05f), pierre = Mathf.CeilToInt((float)o.lu.PierreSurPlaceKg / (PIERRE_PAR_TAS * parTas) - 0.05f);
            foreach (var (b, dePierre) in o.tas) { bool la = dePierre ? pierre-- > 0 : bois-- > 0; if (b.objet.activeSelf != la) b.objet.SetActive(la); }
        }

        // Des piquets et une corde tracent la maison promise à un lot nu, jusqu'à ce que ses bois se lèvent. Une ruine garde la place tant
        // qu'on ne l'a pas déblayée ; un puits n'a pas de tracé.
        void Jalonner()
        {
            var voulus = new HashSet<int>(Etat.Promis.Where(p => p.ouvrage == ClientCite.MAISON && !debout.ContainsKey(p.lot)).Select(p => p.lot)); foreach (var o in ouverts.Values) if (o.Maison && o.tombe && o.lu.Etapes[CHARPENTE].Part <= 0) voulus.Add(o.lu.Lot); voulus.ExceptWith(brulees.Keys);
            foreach (int r in piquets.Keys.Where(r => !voulus.Contains(r)).ToList()) { ville.Retirer(piquets[r]); piquets.Remove(r); }
            foreach (int r in voulus)
            {
                if (piquets.ContainsKey(r)) continue; var l = Site.Lots[r]; var c = new Ouvrages.Composeur(ville.Kit, Graine(r, 54), 2); float w = l.Largeur, d = l.Profondeur; Vector3 ou = new Vector3(l.A.x, Seuil(l, Sol), l.A.y); var tour = Quaternion.Euler(0, Lacet(P(l.Vers)), 0);
                foreach (var (a, b) in new[] { (new float2(0.2f, 0.2f), new float2(w - 0.2f, 0.2f)), (new float2(w - 0.2f, 0.2f), new float2(w - 0.2f, d - 0.2f)), (new float2(w - 0.2f, d - 0.2f), new float2(0.2f, d - 0.2f)), (new float2(0.2f, d - 0.2f), new float2(0.2f, 0.2f)) })
                {
                    float long_ = math.distance(a, b); int n = math.max(1, (int)math.round(long_ / KitDeMontagne.TRAVEE)); float2 e = (b - a) / n;
                    for (int k = 0; k < n; k++) { float2 q = a + e * k; Vector3 p = ou + tour * new Vector3(q.x, 0, q.y); c.Poser("piquet", new float3(q.x, Sol(p.x, p.z) - ou.y, q.y), math.atan2(-e.y, e.x), new float3(long_ / n / KitDeMontagne.TRAVEE, 1, 1)); }
                }
                var trace = ville.Elever(c.Finir(new float4(0, 0, w, d), 0.6f, 0.7f), new float4(-0.3f), ou, Lacet(P(l.Vers)), "Tracé " + r); trace.passager = true; trace.ouvrage = ClientCite.MAISON; trace.lot = r; piquets[r] = trace;
            }
        }

        // ---------- Le bois abattu ----------

        List<(int i, int j, double cumul)> futaie; string coupes; readonly HashSet<int> premiers = new HashSet<int>(); // les lots bâtis dès le premier jour

        // Les cases de futaie du site, dans l'ordre où le monde les abat : la plus proche de la place d'abord. `cumul` : les mètres carrés de
        // futaie pleine que portent celle-ci et toutes celles d'avant.
        public static List<(int i, int j, double cumul)> Futaie(SiteLu s)
        {
            var cases = new List<(double loin, double x, double y, int i, int j, double m2)>(); int n = s.Couvert.Length; double pas = s.PasDuCouvert, cumul = 0;
            for (int j = 0; j < n; j++) for (int i = 0; i < n; i++) { int densite = s.Couvert[j][i] - '0'; if (densite < s.BoisDes) continue; double x = s.Coin.x + (i + 0.5) * pas, y = s.Coin.y + (j + 0.5) * pas; cases.Add((x * x + y * y, x, y, i, j, densite * pas * pas / 9)); }
            cases.Sort((a, b) => a.loin != b.loin ? a.loin.CompareTo(b.loin) : a.x != b.x ? a.x.CompareTo(b.x) : a.y.CompareTo(b.y)); return cases.ConvertAll(c => (c.i, c.j, cumul += c.m2));
        }

        // Fait tomber les arbres que le monde a comptés abattus, les plus proches de la place d'abord, ceux que gênent les murs et
        // les maisons depuis 1400, et ceux d'un camp.
        void Defricher()
        {
            int n = Site.Couvert.Length; float pas = Site.PasDuCouvert; futaie ??= Futaie(Site);
            const double DEGRES = 6; int rang = futaie.FindIndex(c => c.cumul > Etat.CoupeM2); if (rang < 0) rang = futaie.Count; double avant = rang > 0 ? futaie[rang - 1].cumul : 0, part = rang < futaie.Count ? math.floor((Etat.CoupeM2 - avant) / (futaie[rang].cumul - avant) * DEGRES) / DEGRES : 0;
            var lots = debout.Values.Concat(leves.Values).Concat(brulees.Values.Select(q => q.lot)).Concat(creuses.Keys.Concat(ouverts.Values.Where(o => o.SurUnLot).Select(o => o.lu.Lot)).Select(r => Site.Lots[r])).Select(l => l.Rang).Where(r => !premiers.Contains(r)).Distinct().OrderBy(r => r).ToList(); int fort = Vers(ClientCite.FORTERESSE, EtapeDeLaForteresse), autour = Vers(ClientCite.ENCEINTE, EtapeDeLEnceinte);
            string etat = rang + " " + part.ToString("0.00") + " " + string.Join(",", lots) + " " + fort + " " + autour + " " + camps; if (etat == coupes) return; coupes = etat;
            var coupees = new Dictionary<int2, double>(); for (int k = 0; k < rang; k++) coupees[new int2(futaie[k].i, futaie[k].j)] = 1; if (part > 0) coupees[new int2(futaie[rang].i, futaie[rang].j)] = part;
            var rectangles = lots.Select(r => { var l = Site.Lots[r]; return (o: P(l.A), u: P(l.Vers), v: P(l.VersLeFond), bas: new float2(-1.6f, -3), haut: new float2(l.Largeur + 1.6f, l.Profondeur + 3.4f)); }).ToList();
            void Pan(float2 a, float2 b) { float2 d = math.normalize(b - a); rectangles.Add((a, d, new float2(-d.y, d.x), new float2(-6, -5), new float2(math.distance(a, b) + 6, 8))); }
            for (int e = Site.EtapeDeLEnceinte + 1; e <= autour; e++) foreach (var (a, b) in PansNeufs(Site, e)) Pan(a, b);
            foreach (var g in Site.Ouvrages) if (g.Etape > Site.EtapeDeLaForteresse && g.Etape <= fort) if (g.Points != null) for (int k = 0; k + 1 < g.Points.Length; k++) Pan(P(g.Points[k]), P(g.Points[k + 1])); else { math.sincos(math.radians(g.Cap), out float s, out float c); float2 x = new float2(c, -s); float w = math.max(3, g.Travees * KitDeMontagne.TRAVEE / 2); Pan(P(g.Milieu) - x * w, P(g.Milieu) + x * w); }
            // Un arbre se juge vite : un carreau de huit mètres dit d'abord si un ouvrage passe par là.
            const float CASE = 8; var pres = new Dictionary<int2, List<int>>();
            for (int k = 0; k < rectangles.Count; k++)
            {
                var (o, u, v, bas, haut) = rectangles[k]; float2 p0 = float.MaxValue, p1 = float.MinValue; for (int q = 0; q < 4; q++) { float2 p = o + u * ((q & 1) == 0 ? bas.x : haut.x) + v * ((q >> 1) == 0 ? bas.y : haut.y); p0 = math.min(p0, p); p1 = math.max(p1, p); }
                int2 c0 = (int2)math.floor(p0 / CASE), c1 = (int2)math.floor(p1 / CASE); for (int y = c0.y; y <= c1.y; y++) for (int x = c0.x; x <= c1.x; x++) { var c = new int2(x, y); if (!pres.TryGetValue(c, out var liste)) pres[c] = liste = new List<int>(); liste.Add(k); }
            }
            // Les cases du bois où quelque chose tombe : ailleurs, la forêt ne se regarde pas.
            var touchees = new HashSet<int2>(coupees.Keys); foreach (var c in pres.Keys) foreach (var coin in new[] { new int2(0, 0), new int2(1, 0), new int2(0, 1), new int2(1, 1) }) touchees.Add((int2)math.floor((new float2(c + coin) * CASE - P(Site.Coin)) / pas));
            bool Touche(float2 bas, float2 haut) { if (camp != null && math.all(haut > camp.Bas) && math.all(bas < camp.Haut)) return true; int2 a = math.max(0, (int2)math.floor((bas - P(Site.Coin)) / pas)), b = math.min(n - 1, (int2)math.floor((haut - P(Site.Coin)) / pas)); for (int y = a.y; y <= b.y; y++) for (int x = a.x; x <= b.x; x++) if (touchees.Contains(new int2(x, y))) return true; return false; }
            ville.Foret.Couper(Touche, (p, tirage) =>
            {
                if (coupees.TryGetValue((int2)math.floor((p - P(Site.Coin)) / pas), out double coupee) && tirage < coupee || camp != null && camp.Tombe(p, tirage)) return true;
                if (pres.TryGetValue((int2)math.floor(p / CASE), out var liste)) foreach (int k in liste) { var (o, u, v, bas, haut) = rectangles[k]; float2 q = new float2(math.dot(p - o, u), math.dot(p - o, v)); if (math.all(q > bas) && math.all(q < haut)) return true; }
                return false;
            });
        }
        // L'étape d'un grand ouvrage, chantier compris.
        int Vers(string ouvrage, int etape) => ouverts.TryGetValue((ouvrage, -1), out var o) ? math.max(etape, o.lu.Vers) : etape;

        // ---------- La carrière ----------

        // D'où vient la pierre : un carreau taillé dans le coteau, ses blocs, sa grue, une charrette qui attend.
        void Carriere()
        {
            if (Site.Carriere == null) return; var c = Site.Carriere; math.sincos(math.radians(c.Cap), out float s, out float co); float2 x = new float2(co, -s), z = new float2(s, co), o = P(c.Milieu); uint g = Graine(0, 55);
            Batiment Mettre(string piece, float dx, float dz, float cap, float taille = 1) { float2 p = o + x * dx + z * dz; return ville.Disposer(piece, new Vector3(p.x, Sol(p) - 0.03f, p.y), c.Cap + cap, g++, taille); }
            foreach (var (dx, dz, cap, taille) in new[] { (-13f, 9f, 12f, 1.7f), (-8.5f, 11f, 80f, 1.5f), (-3f, 12.5f, 5f, 1.8f), (6f, 11f, 40f, 1.6f), (12f, 7f, 100f, 1.7f), (-15f, 1f, 65f, 1.3f), (3f, -9f, 20f, 1.2f), (8f, -10.5f, 95f, 1.2f) }) Mettre("blocs", dx, dz, cap, taille);
            Mettre("grue_pied", -1.5f, 4, 20, 1.35f); Mettre("grue_tete", -1.5f, 4, 55, 1.35f); Mettre("charrette", 6.5f, -3, 25); Mettre("charrette", -9, -8, 150); Mettre("chevalets", 13, -5, 75); Mettre("grumes", -16, -9, 15); Mettre("tonneau", 11, -9.5f, 0);
        }
    }
}
