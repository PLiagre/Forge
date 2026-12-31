using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.SceneManagement;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // La cité de montagne du monde : elle lit au service le site de la cellule, sa ville au premier jour et ce qui y a changé depuis, puis
    // dresse le terrain, la rivière, les bois, les maisons, les murs et la forteresse. Elle ne décide ni d'une place ni d'un nombre : ce
    // qui est bâti, où, et de quel niveau, vient de `/site`, de `/plan` et de `/cite`.
    [RequireComponent(typeof(VilleDeMontagne)), DefaultExecutionOrder(-10)]
    public sealed partial class CiteDeMontagne : MonoBehaviour, IVuesDEssai
    {
        public const string SCENE = "Forge_Montagne_Ville", SAVOIE = "grande-12"; // la maison dont la croix pend aux portes des villes qu'elle tient
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(30);

        [NonSerialized] public int port = PortDuService.Valeur;
        public long cellule = 10433;

        public SiteLu Site { get; private set; }
        public PlanLu Plan { get; private set; }
        public CiteLue Etat { get; private set; }       // la cité telle que le monde la dit ; le décor la rejoint
        public string Absence { get; private set; }     // pourquoi la cité ne s'est pas dressée, ou ne suit plus le monde ; null tant que tout va bien
        public bool Batie { get; private set; }
        public Cadrage Cadrage { get; private set; } = new Cadrage();
        public bool EnArmes { get; private set; }       // une bataille s'y livre : personne dans ses rues, et rien n'y change que ce que la bataille en dit
        public int EtapeDeLaForteresse { get; private set; }
        public int EtapeDeLEnceinte { get; private set; }
        public readonly Dictionary<int, Batiment> Maisons = new Dictionary<int, Batiment>(); // par rang de lot
        readonly Dictionary<int, LotDuSite> debout = new Dictionary<int, LotDuSite>(), leves = new Dictionary<int, LotDuSite>(); // par rang : les lots dont la maison se tient, ceux dont une maison monte
        readonly List<(int rang, Batiment b)> chateau = new List<(int, Batiment)>(), enceinte = new List<(int, Batiment)>(); // leurs ouvrages debout

        VilleDeMontagne ville; SaisonDeLaCite saison; Lointain lointain; Falaises falaises; ScenesDeLaCite scenes; Voisinage voisins; Dictionary<int, int> enseignes; Task<(Lecture<SiteLu> site, LecturePlan plan, Lecture<CiteLue> cite)> lecture;

        // Lancé avec `-forgeCite`, le jeu s'ouvre dans la cité de la cellule `-forgeCell`, sans passer par la carte.
        public const string ARGUMENT = "-forgeCite";
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void AuLancement()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), ARGUMENT) >= 0 && SceneManager.GetActiveScene().name != SCENE) SceneManager.LoadScene(SCENE);
        }

        // Un lot de cette ville qui attend sa maison : rien n'y est bâti ni creusé, rien n'y monte, rien n'y est promis. Une ruine n'y change rien.
        public bool Libre(LotDuSite l) => !debout.ContainsKey(l.Rang) && !ouverts.ContainsKey((ClientCite.MAISON, l.Rang)) && !Etat.Puits.Contains(l.Rang) && !Promis(ClientCite.MAISON, l.Rang) && (l.Quartier != "village" || Site.Parties.Contains("village"));
        public bool Promis(string ouvrage, int lot = -1) => Etat.Promis.Contains((ouvrage, lot));

        // La cité de cette cellule, dressée dans une ville encore vide pour qu'une bataille s'y livre.
        public static CiteDeMontagne PourUnAssaut(VilleDeMontagne ville, int port, long cellule) { var c = ville.gameObject.AddComponent<CiteDeMontagne>(); c.port = port; c.cellule = cellule; c.EnArmes = true; return c; }

        // De même, d'une ville que le monde ne dessine pas : son site, son plan et son état ont été composés pour cette bataille, et `cadrage` dit d'où on la voit.
        public static CiteDeMontagne PourUnAssaut(VilleDeMontagne ville, SiteLu site, PlanLu plan, CiteLue cite, Cadrage cadrage)
        {
            var c = ville.gameObject.AddComponent<CiteDeMontagne>(); c.cellule = site.CellId; c.EnArmes = true; c.Cadrage = cadrage; c.lecture = Task.FromResult((Lecture<SiteLu>.De(site), LecturePlan.De(plan), Lecture<CiteLue>.De(cite))); return c;
        }

        void Start()
        {
            ville = GetComponent<VilleDeMontagne>(); ville.Preparer(); ville.Ambiance.AltitudeDuSol = Cadrage.Altitude; ville.Ambiance.Appliquer(Saison.Hiver); if (EnArmes) { if (lecture == null) Lire(); return; }
            long? remise = PassageALaCapitale.PrendreCelluleRemise(gameObject.scene.name); if (remise != null) cellule = remise.Value;
            else if (Array.IndexOf(Environment.GetCommandLineArgs(), PanneauLieu.ARGUMENT_CELLULE) >= 0) { cellule = PanneauLieu.LireCellule(Environment.GetCommandLineArgs(), cellule, out string erreur); if (erreur != null) { Manquer(erreur); return; } }
            if (!SaisonDeLaCite.Suspendues) { saison = gameObject.AddComponent<SaisonDeLaCite>(); saison.Suivre(port, ville.Ambiance); }
            Rues = gameObject.AddComponent<RuesDeLaCite>(); Rues.Suivre(this, ville); Lire();
        }
        void Lire()
        {
            int p = port; long c = cellule;
            lecture = Task.Run(() => { using (var sites = new ClientSite(p, DELAI)) using (var plans = new ClientPlan(p, DELAI)) using (var cites = new ClientCite(p, DELAI)) return (sites.Lire(c), plans.Lire(c), cites.Lire(c)); });
        }

        void Update()
        {
            if (Rangement != null) Entasser(ville.Ambiance.Actuelle.meules);
            if (fumees != null) { fumees.Fument = ville.Ambiance.Actuelle.feux; fumees.Brulent = Mathf.InverseLerp(0.08f, 0.45f, ville.Ambiance.Actuelle.fenetres); }
            Monter(Time.unscaledDeltaTime); Bruler(Time.unscaledDeltaTime); if (Batie && !EnArmes) Suivre();
            if (lecture == null || !lecture.IsCompleted) return;
            var fini = lecture; lecture = null;
            if (fini.IsFaulted) { Manquer("cité : " + fini.Exception.GetBaseException().Message); return; }
            var (site, plan, cite) = fini.Result;
            if (!site.Presente || plan.Plan == null || !cite.Presente) { Manquer(site.Absence ?? plan.Absence ?? cite.Absence); return; }
            if (plan.Plan.Base == null) { Manquer("plan : la ville au premier jour n'est pas servie"); return; }
            Site = site.Donnees; Plan = plan.Plan; Etat = cite.Donnees; StartCoroutine(Surveiller(Batir()));
        }
        // Un travail étalé sur plusieurs images : s'il échoue, la cité dit pourquoi au lieu de rester à moitié dressée sans un mot.
        IEnumerator Surveiller(IEnumerator travail)
        {
            while (true)
            {
                object pas; try { if (!travail.MoveNext()) yield break; pas = travail.Current; } catch (Exception e) { Debug.LogException(e, this); Manquer("cité : " + e.Message); yield break; }
                yield return pas;
            }
        }
        ReglagesDeMontagne horizon; // la copie des réglages qui montre un autre horizon
        void OnDestroy() { EteindreTout(); if (horizon != null) Destroy(horizon); }
        void Manquer(string cause) { Absence = cause; Debug.LogError("CITÉ : " + cause, this); }

        public static uint Graine(int rang, uint sel = 1) => math.max(1u, math.hash(new uint2((uint)rang + 1, sel)));
        public float Sol(float x, float z) => ville.Sol.Hauteur(x, z);
        float Sol(float2 p) => ville.Sol.Hauteur(p.x, p.y);
        static float2 P(Vector2 v) => new float2(v.x, v.y);

        // ---------- Dresser la cité ----------

        // Le lot de ce rang, sa maison devenue ce que le monde en dit.
        LotDuSite Bati(long rang, string usage, int niveau, int etages) => rang >= 0 && rang < Site.Lots.Count ? Site.Lots[(int)rang].Avec(usage, niveau, etages) : throw new InvalidOperationException("maison sur un lot absent du site : " + rang);
        List<LotDuSite> Batis() => debout.Values.OrderBy(l => l.Rang).ToList();
        // Qui est voisin de qui : les maisons debout, et celles qui montent.
        void Recenser() => voisins = new Voisinage(debout.Values.Concat(leves.Values.Where(l => !debout.ContainsKey(l.Rang))).OrderBy(l => l.Rang));
        bool ATerre(LotDuSite l) => !debout.ContainsKey(l.Rang);

        // Par tranches, pour que la fenêtre réponde : le terrain, puis les maisons, puis les ouvrages, puis les chantiers ouverts.
        IEnumerator Batir()
        {
            foreach (var m in Plan.Base.Maisons)
            {
                if (m.Lot == null || m.Lot < 0 || m.Lot >= Site.Lots.Count) { Manquer("plan : maison sans lot du site"); yield break; }
                var l = Site.Lots[(int)m.Lot]; premiers.Add(l.Rang); debout[l.Rang] = l;
            }
            foreach (var m in Etat.Maisons) debout[m.Lot] = Bati(m.Lot, m.Usage, m.Niveau, m.Etages); foreach (var r in Etat.Ruines) debout.Remove(r.Lot);
            remparts = new Remparts(ville, Sol); enseignes = Enseignes(Site.Lots); EtapeDeLaForteresse = Etat.Forteresse; EtapeDeLEnceinte = Etat.Enceinte; Recenser(); var batis = Batis();
            scenes = new ScenesDeLaCite(Site, l => premiers.Contains(l.Rang), Cadrage); Enfricher(); releve = ReliefDuSite.Faire(Site, batis, Travailles(), scenes.Sentiers); ville.Sol.Poser(releve.coin, releve.largeur, releve.hauteurs, ReliefDuSite.COTE, releve.masques, ReliefDuSite.COTE, releve.cultures, releve.roches);
            if (Cadrage.Horizon != null) { horizon = Instantiate(ville.reglages); horizon.lointain = Cadrage.Horizon; } lointain = Enfant("Lointain").AddComponent<Lointain>(); lointain.Preparer(horizon != null ? horizon : ville.reglages); lointain.Poser(releve.largeur / 2, Sol, Couvert);
            if (Site.Eau.Length > 1) Enfant("Rivière").AddComponent<Riviere>().Poser(ville.reglages, Site.Eau, Site.LargeurDeLEau);
            var montre = System.Diagnostics.Stopwatch.StartNew(); falaises = Enfant("Falaises").AddComponent<Falaises>(); falaises.Sculpter(ville.reglages, releve);
            Debug.Log("MONTAGNE : " + falaises.Tuiles + " tuiles de falaise, " + falaises.Triangles + " triangles, " + falaises.Vires.Count + " replats, en " + montre.ElapsedMilliseconds + " ms");
            yield return null;
            Boiser(Site.Lots.Where(l => premiers.Contains(l.Rang)));
            yield return null;
            double debut = Time.realtimeSinceStartupAsDouble;
            foreach (var l in batis)
            {
                Maisons[l.Rang] = Maison(l); cles[l.Rang] = Cle(l);
                if (Time.realtimeSinceStartupAsDouble - debut > 0.03) { yield return null; debut = Time.realtimeSinceStartupAsDouble; }
            }
            foreach (var pont in Site.Ponts) Pont(new float2(pont.Milieu.x, pont.Milieu.y), pont.Milieu.z, pont.Cap, pont.Arches, Graine(pont.Arches, 5));
            enceinte.AddRange(Murailles(EtapeDeLEnceinte, debout: true)); yield return null;
            chateau.AddRange(Forteresse(EtapeDeLaForteresse, debout: true)); yield return null;
            Terrasses(); Communs(); Carriere(); yield return null;
            Rocher(); yield return null;
            for (var m = Meubler(); m.MoveNext();) yield return m.Current;
            for (var a = Accorder(Etat, true); a.MoveNext();) yield return a.Current;
            ville.RefaireLeCiel(Cadrage.CoinDuCiel, Cadrage.CoteDuCiel, 4096);
            // La première image est entière, à sa saison : ce que l'œil voit de près n'attend pas, et la date non plus.
            while (saison != null && saison.Date == null && saison.Absence == null) yield return null;
            ville.DetaillerIci(ville.vue.transform.position, ville.vue.fieldOfView);
            Batie = true;
        }

        GameObject Enfant(string nom) { var go = new GameObject(nom) { layer = gameObject.layer }; go.transform.SetParent(transform, false); return go; }

        // ---------- Les maisons ----------

        // Qui touche qui : deux maisons mitoyennes partagent un coin de façade.
        public sealed class Voisinage
        {
            readonly Dictionary<int2, List<LotDuSite>> cases = new Dictionary<int2, List<LotDuSite>>();
            static int2 Case(Vector2 p) => (int2)math.floor(P(p));
            public Voisinage(IEnumerable<LotDuSite> lots)
            {
                foreach (var l in lots) foreach (var p in new[] { l.A, l.B }) { var c = Case(p); if (!cases.TryGetValue(c, out var q)) cases[c] = q = new List<LotDuSite>(); q.Add(l); }
            }
            LotDuSite Pres(Vector2 p, Func<LotDuSite, Vector2> coin, LotDuSite sauf)
            {
                var c = Case(p); LotDuSite trouve = null; float d = 0.45f;
                for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) if (cases.TryGetValue(c + new int2(i, j), out var q)) foreach (var l in q) if (l != sauf && Vector2.Distance(coin(l), p) < d && Vector2.Dot(l.Vers, sauf.Vers) > 0.94f) { trouve = l; d = Vector2.Distance(coin(l), p); }
                return trouve;
            }
            public LotDuSite Gauche(LotDuSite l) => Pres(l.A, x => x.B, l);
            public LotDuSite Droite(LotDuSite l) => Pres(l.B, x => x.A, l);
        }

        // Le seuil d'une maison : juste au-dessus du plus haut point de sa façade ; son socle rattrape le reste.
        public static float Seuil(LotDuSite l, Func<float, float, float> sol) { Vector2 m = (l.A + l.B) / 2; return math.max(math.max(sol(l.A.x, l.A.y), sol(l.B.x, l.B.y)), sol(m.x, m.y)) + 0.16f; }

        // `aTerre` : la maison de ce lot n'est pas debout, une autre y monte.
        public static FicheDeMaison Fiche(LotDuSite l, int niveau, Voisinage voisins, Func<float, float, float> sol, Func<LotDuSite, bool> aTerre = null, IReadOnlyDictionary<int, int> enseignes = null)
        {
            float seuil = Seuil(l, sol); Vector2 n = l.VersLeFond * l.Profondeur, c = l.A + n, e = l.B + n;
            var f = new FicheDeMaison
            {
                graine = Graine(l.Rang), niveau = niveau, largeur = l.Largeur, profondeur = l.Profondeur, etages = l.Etages, pignonSurRue = l.Pignon, classe = l.Classe,
                usage = l.Boutique ? UsageDeMaison.Echoppe : l.Usage == "etable" ? UsageDeMaison.Etable : UsageDeMaison.Logis, dosVisible = true,
                sol = new float4(sol(l.A.x, l.A.y), sol(l.B.x, l.B.y), sol(c.x, c.y), sol(e.x, e.y)) - seuil, enseigne = DU_METIER.TryGetValue(l.Usage, out int metier) ? metier : enseignes != null ? enseignes[l.Rang] : -1,
            };
            var g = voisins.Gauche(l); var d = voisins.Droite(l);
            if (g != null) { f.voisinGauche = CompositionDeMaison.HauteurDuMur(g.Etages) + Seuil(g, sol) - seuil; f.nuGauche = aTerre != null && aTerre(g); }
            if (d != null) { f.voisinDroit = CompositionDeMaison.HauteurDuMur(d.Etages) + Seuil(d, sol) - seuil; f.nuDroit = aTerre != null && aTerre(d); }
            return f;
        }

        // L'enseigne d'un atelier est celle de son métier : la botte du tanneur, la miche, les ciseaux, le marteau, ou une planche nue.
        static readonly Dictionary<string, int> DU_METIER = new Dictionary<string, int> { { "tannerie", 1 }, { "four", 4 }, { "tissage", 7 }, { "forge", 9 }, { "moulin", 0 }, { "scierie", 0 } };

        // L'enseigne que pendrait chaque lot, s'il tenait boutique : celle dont la plus proche pareille est la plus loin. Les échoppes du
        // premier jour choisissent d'abord. Tout le site a la sienne d'avance : une maison qui se bâtit ne change pas celle des autres.
        public static Dictionary<int, int> Enseignes(IEnumerable<LotDuSite> lots)
        {
            const int N = CompositionDeMaison.ENSEIGNES; var choix = new Dictionary<int, int>(); var pendues = Enumerable.Range(0, N).Select(_ => new List<float2>()).ToArray();
            foreach (var l in lots.OrderBy(l => l.Boutique ? 0 : 1).ThenBy(l => l.Rang))
            {
                float2 m = P(l.A + l.B) / 2; int mieux = 0; float loin = -1;
                for (int k = 0; k < N; k++) { int s = (int)((k + Graine(l.Rang, 31)) % N); float d = 1e9f; foreach (var q in pendues[s]) d = math.min(d, math.distancesq(m, q)); if (d > loin) { loin = d; mieux = s; } }
                choix[l.Rang] = mieux; pendues[mieux].Add(m);
            }
            return choix;
        }

        public static float Lacet(float2 d) => math.degrees(math.atan2(-d.y, d.x));
        Batiment Maison(LotDuSite l) { var b = ville.Elever(Fiche(l, l.Niveau, voisins, Sol, ATerre, enseignes), new Vector3(l.A.x, Seuil(l, Sol), l.A.y), Lacet(P(l.Vers)), "Maison " + l.Rang, true); b.ouvrage = ClientCite.MAISON; b.lot = l.Rang; return b; }

        // Tout ce dont dépend l'allure d'une maison : tant que rien n'en change, elle reste comme elle est.
        readonly Dictionary<int, (string, int, int, bool, int, bool)> cles = new Dictionary<int, (string, int, int, bool, int, bool)>();
        (string, int, int, bool, int, bool) Cle(LotDuSite l) { var g = voisins.Gauche(l); var d = voisins.Droite(l); return (l.Usage, l.Niveau, g?.Etages ?? -1, g != null && ATerre(g), d?.Etages ?? -1, d != null && ATerre(d)); }

        // ---------- Les ouvrages ----------

        // L'origine d'un ouvrage, quand on le pose par le milieu de son emprise, ou par `centre`.
        public static float2 Origine(MaisonComposee m, float2 milieu, float cap, float2? centre = null) { float2 c = centre ?? (m.emprise.xy + m.emprise.zw) / 2; math.sincos(math.radians(cap), out float s, out float co); return milieu - new float2(co, -s) * c.x - new float2(s, co) * c.y; }

        // Pose un ouvrage par le milieu de son emprise. Son sol est le plus bas de ses coins, à un pas près : il s'enterre un peu
        // plutôt que de flotter.
        Batiment Poser(MaisonComposee m, float2 milieu, float cap, string nom, float? niveau = null, float2? centre = null)
        {
            float2 ici = Origine(m, milieu, cap, centre); var q = Quaternion.Euler(0, cap, 0); var o = new Vector3(ici.x, 0, ici.y);
            float4 sols = default; float4 e = m.emprise; float2[] coins = { e.xy, e.zy, e.xw, e.zw };
            for (int k = 0; k < 4; k++) { Vector3 p = o + q * new Vector3(coins[k].x, 0, coins[k].y); sols[k] = Sol(p.x, p.z); }
            float y = niveau ?? math.min(math.cmax(sols), math.csum(sols) / 4 + 0.4f);
            return ville.Elever(m, sols - y, new Vector3(o.x, y, o.z), cap, nom, true);
        }

        void Pont(float2 milieu, float niveau, float cap, int arches, uint graine) => Poser(Ouvrages.Pont(ville.Kit, graine, arches), milieu, cap, "Pont", niveau);

        // L'enceinte du bourg à cette étape : une tour à chaque angle, une porte où une rue sort, un pan de mur entre deux. `neufs` : ce que
        // l'étape d'avant n'avait pas. `debout` : ce sont désormais les murs de la ville ; leurs portes ont des vantaux, et un assaut peut les
        // percer. Une tour tient sa graine de sa place : elle reste la même quand les murs s'étendent.
        IEnumerable<(int rang, Batiment b)> Murailles(int etape, bool neufs = false, bool debout = false)
        {
            if (debout) { pans.Clear(); portes.RemoveAll(q => q.ouvrage == ClientCite.ENCEINTE); }
            if (etape == 0) yield break;
            var e = Site.Enceintes[etape - 1]; var avant = neufs && etape > 1 ? Site.Enceintes[etape - 2] : null; var c = e.Contour; float r = Ouvrages.RAYON_DE_TOUR * 0.6f; const float PORTE = 3.6f;
            bool EstPorte(EnceinteDuSite x, Vector2 v) => x.Portes.Any(p => Vector2.Distance(p.ou, v) < 1);
            bool Deja(Vector2 v) => avant != null && Array.IndexOf(avant.Contour, v) >= 0 && EstPorte(avant, v) == EstPorte(e, v);
            bool DejaUnPan(Vector2 a, Vector2 b) { int k = avant == null ? -1 : Array.IndexOf(avant.Contour, a); return k >= 0 && k + 1 < avant.Contour.Length && avant.Contour[k + 1] == b; }
            Batiment Des(Batiment b) { if (b != null) b.ouvrage = ClientCite.ENCEINTE; return b; }
            for (int i = 0; i < c.Length; i++)
            {
                uint g = Graine(Mathf.RoundToInt(c[i].x) * 4099 + Mathf.RoundToInt(c[i].y), 40); float2 p = P(c[i]), apres = P(c[math.min(i + 1, c.Length - 1)]), d = math.normalize(P(e.Apres(i)) - P(e.Avant(i)));
                if (i < e.Angles && !Deja(c[i]))
                {
                    if (!EstPorte(e, c[i])) yield return (i, Des(Poser(Ouvrages.TourRonde(ville.Kit, g, 3 + (int)(g % 2), false, g % 5 != 0), p, Lacet(d), "Tour des murs " + i)));
                    else
                    {
                        var corps = Des(Poser(Ouvrages.Porte(ville.Kit, g, 3, false, true, !debout), p - new float2(-d.y, d.x) * -1.4f, Lacet(d), "Porte " + i, Sol(p) + 0.05f)); yield return (i, corps);
                        if (debout) { var q = remparts.Garnir(corps, p, g, e.Portes.Find(x => Vector2.Distance(x.ou, c[i]) < 1).nom); portes.Add(q); yield return (i, q.vantaux); }
                    }
                }
                if (i + 1 >= c.Length || DejaUnPan(c[i], c[i + 1])) continue;
                var pan = remparts.Courir(p, apres, EstPorte(e, c[i]) ? PORTE : r, EstPorte(e, c[i + 1]) ? PORTE : r, g + 7, false, "Mur " + i, ClientCite.ENCEINTE); if (pan == null) continue; if (debout) { pan.rang = i; pans.Add(pan); } yield return (i, pan.mur);
            }
        }

        // Un ouvrage du site, composé d'après sa sorte, et le milieu de son emprise dans son repère. Nul pour un mur, qui suit ses points.
        // `vantaux` : ceux d'une porte sont de la pièce.
        public static MaisonComposee Ouvrage(KitCharge kit, OuvrageDuSite o, uint graine, out float2? milieu, bool vantaux = true)
        {
            milieu = null;
            switch (o.Sorte)
            {
                case "tour_carree": case "clocher": return Ouvrages.TourCarree(kit, graine, o.Travees, o.Niveaux, true, false);
                case "donjon": return Ouvrages.TourCarree(kit, graine, o.Travees, o.Niveaux, true, true);
                case "logis": milieu = new float2(o.Travees * KitDeMontagne.TRAVEE / 2, 3.75f); return Ouvrages.Logis(kit, graine, o.Travees, o.Niveaux, o.Tourelle);
                case "chapelle": case "eglise": return Ouvrages.Chapelle(kit, graine, o.Travees, true);
                case "tour_ronde": case "grosse_tour": return Ouvrages.TourRonde(kit, graine, o.Niveaux, o.Sorte == "grosse_tour", true);
                case "porte": milieu = new float2(3.75f, 3); return Ouvrages.Porte(kit, graine, o.Niveaux, o.Flanquee, true, vantaux);
                case "pont": return Ouvrages.Pont(kit, graine, o.Arches);
                case "halle": return Ouvrages.Halle(kit, graine, o.Fermes);
                case "grenier": return Ouvrages.Grenier(kit, graine);
                case "four": return Ouvrages.Four(kit, graine);
                default: throw new InvalidOperationException("ouvrage inconnu du kit : " + o.Sorte);
            }
        }

        // Le château à cette étape, chaque pièce avec le rang de son ouvrage. `neufs` : ce que l'étape ajoute. `debout` : c'est désormais celui
        // de la ville, et les vantaux de sa porte jouent.
        IEnumerable<(int rang, Batiment b)> Forteresse(int etape, bool neufs = false, bool debout = false)
        {
            if (debout) portes.RemoveAll(q => q.ouvrage == ClientCite.FORTERESSE);
            Batiment Du(Batiment b) { if (b != null) b.ouvrage = ClientCite.FORTERESSE; return b; }
            for (int i = 0; i < Site.Ouvrages.Count; i++)
            {
                var o = Site.Ouvrages[i]; if (neufs ? o.Etape != etape : !o.Tient(etape)) continue;
                uint g = Graine(i, 60); string nom = "Château " + o.Sorte + " " + i; float2 p = P(o.Milieu);
                if (o.Points == null)
                {
                    float? niveau = o.Sorte == "pont" ? Site.NiveauDeLaForteresse : o.Sorte == "porte" ? Sol(p) + 0.05f : (float?)null; var m = Ouvrage(ville.Kit, o, g, out var milieu, !debout);
                    var corps = Du(Poser(m, p, o.Cap, nom, niveau, milieu)); yield return (i, corps); if (debout && o.Sorte == "porte") { var q = remparts.Garnir(corps, p, g, nom); portes.Add(q); yield return (i, q.vantaux); } continue;
                }
                bool Tenu(Vector2 v) => Site.Ouvrages.Any(t => t.Tient(etape) && (t.Sorte == "tour_ronde" || t.Sorte == "grosse_tour") && Vector2.Distance(t.Milieu, v) < 1);
                for (int k = 1; k + 1 < o.Points.Length; k++) if (!Tenu(o.Points[k])) yield return (i, Du(Poser(Ouvrages.Pilier(ville.Kit, g + 30 + (uint)k), P(o.Points[k]), 0, nom + ".angle " + k)));
                for (int k = 0; k + 1 < o.Points.Length; k++)
                {
                    // Une courtine s'arrête dans la tour ou le pilier qui tient son bout, à son bout sinon.
                    float Tour(Vector2 v) => Tenu(v) ? Ouvrages.RAYON_DE_TOUR * 0.6f : Array.IndexOf(o.Points, v) % (o.Points.Length - 1) != 0 ? 0.3f : -0.4f;
                    var pan = remparts.Courir(P(o.Points[k]), P(o.Points[k + 1]), Tour(o.Points[k]), Tour(o.Points[k + 1]), g + (uint)k, o.Hourdee, nom + "." + k, ClientCite.FORTERESSE); if (pan != null) yield return (i, pan.mur);
                }
            }
        }

        static Vector2[] DehorsADroite(Vector2[] c)
        {
            float aire = 0; for (int i = 0; i < c.Length; i++) { Vector2 a = c[i], b = c[(i + 1) % c.Length]; aire += a.x * b.y - b.x * a.y; }
            return aire > 0 ? c : c.Reverse().ToArray();
        }

        // Les murs qui tiennent une terrasse, là où le sol dehors est plus bas qu'elle : chacun de `a` vers `b`, dehors à droite, et ce
        // qui le rejoint à ses bouts. Deux murs voisins se croisent sur leur angle.
        const float AVANCE_DU_MUR = 0.8f; // du bord de la terrasse au mur
        static List<(float2 a, float2 b, int travees, bool debut, bool fin, float2 angle)> MursDeTerrasse(TerrasseDuSite t, Func<float, float, float> sol)
        {
            var c = DehorsADroite(t.Contour).Select(P).ToArray(); int n = c.Length; var rend = new List<(float2, float2, int, bool, bool, float2)>();
            var d = Enumerable.Range(0, n).Select(i => math.normalize(c[(i + 1) % n] - c[i])).ToArray(); var dehors = d.Select(v => new float2(v.y, -v.x)).ToArray();
            var coin = Enumerable.Range(0, n).Select(i => { float2 u = dehors[(i + n - 1) % n], v = dehors[i]; return c[i] + (u + v) * AVANCE_DU_MUR / (1 + math.dot(u, v)); }).ToArray();
            var tient = Enumerable.Range(0, n).Select(i =>
            {
                float2 a = coin[i], e = coin[(i + 1) % n] - a; int m = math.max(2, (int)math.round(math.length(e) / KitDeMontagne.TRAVEE));
                return Enumerable.Range(0, m).Select(k => { float2 q = a + e * ((k + 0.5f) / m) + dehors[i] * AVANCE_DU_MUR; return sol(q.x, q.y) < t.Niveau - 0.5f; }).ToArray();
            }).ToArray();
            for (int i = 0; i < n; i++)
            {
                float2 a = coin[i], e = (coin[(i + 1) % n] - a) / tient[i].Length; var avant = tient[(i + n - 1) % n];
                for (int k = 0, debut = -1; k <= tient[i].Length; k++)
                {
                    bool ici = k < tient[i].Length && tient[i][k]; if (ici && debut < 0) debut = k; if (ici || debut < 0) continue;
                    rend.Add((a + e * debut, a + e * k, k - debut, debut == 0 && avant[avant.Length - 1], k == tient[i].Length && tient[(i + 1) % n][0], math.normalize(d[i] - dehors[(i + n - 1) % n]))); debut = -1;
                }
            }
            return rend;
        }

        // Une terrasse prête à dresser : chaque mur et chaque angle, où le poser, vers où, et de combien l'étirer pour tomber juste.
        public static IEnumerable<(MaisonComposee m, Vector3 ou, float lacet, float etire, string nom)> Terrasse(KitCharge kit, TerrasseDuSite t, Func<float, float, float> sol)
        {
            int i = 0;
            foreach (var (a, b, travees, debut, fin, angle) in MursDeTerrasse(t, sol))
            {
                var ici = new Vector3(a.x, t.Niveau + 0.12f + (i & 1) * 0.012f, a.y); // deux chemins dallés se croisent à l'angle, l'un sur l'autre
                yield return (Ouvrages.Soutenement(kit, travees, Graine(i, 80), _ => 0, debut, fin, true), ici, Lacet(math.normalize(b - a)), math.distance(a, b) / (travees * KitDeMontagne.TRAVEE), "Terrasse " + i);
                if (debut) yield return (Ouvrages.Seul(kit, "soutenement_angle", Graine(i, 81), new float4(-0.2f, -0.2f, 0.4f, 0.4f), 0.1f), ici, Lacet(angle), 1, "Angle de terrasse " + i);
                i++;
            }
        }

        void Terrasses()
        {
            foreach (var t in Site.Terrasses)
            {
                foreach (var (a, b, _, _, _, _) in MursDeTerrasse(t, ville.Sol.Hauteur)) { float2 d = math.normalize(b - a), dehors = new float2(d.y, -d.x); foreach (float loin in new[] { 0.2f, 3.2f, 6.2f }) murs.Add(new float4(a + dehors * loin, b + dehors * loin)); }
                foreach (var (m, ou, lacet, etire, nom) in Terrasse(ville.Kit, t, ville.Sol.Hauteur)) ville.Elever(m, new float4(-6, -6, 0, 0), ou, lacet, nom, true).objet.transform.localScale = new Vector3(etire, 1, 1);
            }
        }

        public static readonly string[] OBJETS = { "puits", "fontaine", "croix" }; // ce qui se pose tel que le kit le donne
        void Communs()
        {
            for (int i = 0; i < Site.Communs.Count; i++)
            {
                var o = Site.Communs[i]; uint g = Graine(i, 90); float2 p = P(o.Milieu); var ici = new Vector3(p.x, Sol(p), p.y);
                if (OBJETS.Contains(o.Sorte)) ville.Disposer(o.Sorte, ici, o.Cap, g % 7);
                else (o.Sorte == "moulin" ? Moulin(o, g) : Poser(Ouvrage(ville.Kit, o, g, out var milieu), p, o.Cap, o.Nom, null, milieu)).commun = o.Nom;
            }
        }

        float NiveauDeLEau(float2 p)
        {
            float d = 1e9f, y = 0;
            for (int i = 0; i + 1 < Site.Eau.Length; i++)
            {
                float2 a = new float2(Site.Eau[i].x, Site.Eau[i].y), e = new float2(Site.Eau[i + 1].x, Site.Eau[i + 1].y) - a; float t = math.saturate(math.dot(p - a, e) / math.lengthsq(e)), k = math.distance(p, a + e * t);
                if (k < d) { d = k; y = math.lerp(Site.Eau[i].z, Site.Eau[i + 1].z, t); }
            }
            return y;
        }

        // Le moulin : une maison de pierre au bord de l'eau, sa roue contre le mur du fond.
        const float FACADE_DU_MOULIN = 9, FOND_DU_MOULIN = 7.5f;
        public static FicheDeMaison FicheDuMoulin(OuvrageDuSite o, uint graine, Func<float, float, float> sol, out Vector3 coin)
        {
            var q = Quaternion.Euler(0, o.Cap, 0); coin = new Vector3(o.Milieu.x, 0, o.Milieu.y) - q * new Vector3(FACADE_DU_MOULIN / 2, 0, FOND_DU_MOULIN / 2); coin.y = sol(o.Milieu.x, o.Milieu.y) + 0.3f; float4 s = default;
            for (int k = 0; k < 4; k++) { Vector3 p = coin + q * new Vector3((k & 1) * FACADE_DU_MOULIN, 0, (k >> 1) * FOND_DU_MOULIN); s[k] = sol(p.x, p.z) - coin.y; }
            return new FicheDeMaison { graine = graine, niveau = 2, largeur = FACADE_DU_MOULIN, profondeur = FOND_DU_MOULIN, etages = 1, usage = UsageDeMaison.Logis, dosVisible = true, sol = s, classe = "paysans" }; // ni guette ni tourelle : la roue tourne contre son mur du fond
        }
        Batiment Moulin(OuvrageDuSite o, uint graine)
        {
            var f = FicheDuMoulin(o, graine, Sol, out Vector3 coin); var b = ville.Elever(f, coin, o.Cap, o.Nom, true);
            Vector3 roue = coin + Quaternion.Euler(0, o.Cap, 0) * new Vector3(FACADE_DU_MOULIN * 0.5f, 0, FOND_DU_MOULIN + 0.75f); ville.Disposer("roue_de_moulin", new Vector3(roue.x, NiveauDeLEau(P(new Vector2(roue.x, roue.z))) + 1.55f, roue.z), o.Cap + 180, graine % 7); return b;
        }

        // ---------- Les rochers ----------

        readonly List<float4> murs = new List<float4>(); // là où un mur se tient ou se tiendra un jour, d'un bout à l'autre

        // Vrai si un rocher posé là, à `marge` près, mordrait un chemin, un mur ou un bâtiment.
        bool Gene(float2 p, float marge)
        {
            const int N = ReliefDuSite.COTE; float t = releve.largeur / N;
            for (int k = 0; k < 9; k++)
            {
                float2 q = p + marge * (k == 0 ? default : new float2(math.cos(k * 0.785f), math.sin(k * 0.785f))); int i = (int)((q.x - releve.coin.x) / t), j = (int)((q.y - releve.coin.y) / t);
                if (i < 0 || j < 0 || i >= N || j >= N || releve.masques[j * N + i].x > 0.25f) return true;
            }
            foreach (var m in murs) { float2 e = m.zw - m.xy; if (math.distance(p, m.xy + e * math.saturate(math.dot(p - m.xy, e) / math.max(1e-4f, math.lengthsq(e)))) < marge + 1.2f) return true; }
            return false;
        }

        void Rocher()
        {
            foreach (var e in Site.Enceintes) for (int i = 0; i + 1 < e.Contour.Length; i++) murs.Add(new float4(P(e.Contour[i]), P(e.Contour[i + 1])));
            foreach (var o in Site.Ouvrages)
                if (o.Points != null) for (int i = 0; i + 1 < o.Points.Length; i++) murs.Add(new float4(P(o.Points[i]), P(o.Points[i + 1])));
                else { math.sincos(math.radians(o.Cap), out float s, out float c); float2 le = new float2(c, -s) * math.max(3, o.Travees * KitDeMontagne.TRAVEE / 2); murs.Add(new float4(P(o.Milieu) - le, P(o.Milieu) + le)); }
            var r = Enfant("Rochers").AddComponent<Rochers>(); r.Preparer(ville.reglages);
            // Un bloc tombé n'encombre ni une terrasse, ni un lot, même s'il attend encore sa maison.
            bool Bloque(float2 p, float marge) => releve.Abord(p).y < marge + 1.5f || Site.Terrasses.Any(t => Dedans(t.Contour, new Vector2(p.x, p.y))) || Gene(p, marge);
            r.Ebouler(releve, Sol, Bloque, falaises.Vires, Graine(0, 70));
            var rive = new List<float2>(); var tirage = new Random(Graine(1, 70));
            for (int i = 0; i + 1 < Site.Eau.Length; i++)
            {
                float2 a = new float2(Site.Eau[i].x, Site.Eau[i].y), d = new float2(Site.Eau[i + 1].x, Site.Eau[i + 1].y) - a; if (math.cmax(math.abs(a)) > 700) continue;
                for (int k = 0; k < 5; k++) { float cote = tirage.NextBool() ? 1 : -1; rive.Add(a + d * tirage.NextFloat() + math.normalize(new float2(-d.y, d.x)) * cote * (Site.LargeurDeLEau / 2 + tirage.NextFloat(-1.6f, 3.2f))); }
            }
            r.Border(rive, Sol, Gene, Graine(2, 70)); Debug.Log("MONTAGNE : " + r.Nombre + " pierres, " + ville.Foret.Nombre + " arbres");
        }
    }
}
