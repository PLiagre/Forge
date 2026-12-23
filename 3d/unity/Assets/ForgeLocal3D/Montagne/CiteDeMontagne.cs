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
    // La cité de montagne du monde : elle lit au service le site de la cellule et sa ville au premier jour, puis dresse le
    // terrain, la rivière, les bois, les maisons, les murs et la forteresse. Elle ne décide ni d'une place ni d'un nombre : ce qui
    // est bâti, où, et de quel niveau, vient de `/site` et de `/plan`.
    [RequireComponent(typeof(VilleDeMontagne)), DefaultExecutionOrder(-10)]
    public sealed partial class CiteDeMontagne : MonoBehaviour, IVuesDEssai
    {
        public const string SCENE = "Forge_Montagne_Ville";
        const float COTE_DU_CIEL = 980; static readonly Vector2 COIN_DU_CIEL = new Vector2(-330, -330); // ce que couvre la carte du ciel : le bourg, le château, le village
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(30);

        public int port = PanneauLieu.DEFAULT_SERVICE_PORT;
        public long cellule = 10433;

        public SiteLu Site { get; private set; }
        public PlanLu Plan { get; private set; }
        public string Absence { get; private set; }     // pourquoi la cité ne s'est pas dressée ; null tant que tout va bien
        public bool Batie { get; private set; }
        public int EtapeDeLaForteresse { get; private set; }
        public int EtapeDeLEnceinte { get; private set; }
        public readonly Dictionary<int, Batiment> Maisons = new Dictionary<int, Batiment>(); // par rang de lot

        VilleDeMontagne ville; SaisonDeLaCite saison; Lointain lointain; Task<(Lecture<SiteLu> site, LecturePlan plan)> lecture;

        // Lancé avec `-forgeCite`, le jeu s'ouvre dans la cité de la cellule `-forgeCell`, sans passer par la carte.
        public const string ARGUMENT = "-forgeCite";
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void AuLancement()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), ARGUMENT) >= 0 && SceneManager.GetActiveScene().name != SCENE) SceneManager.LoadScene(SCENE);
        }

        // Un lot de cette ville qui attend sa maison.
        public bool Libre(LotDuSite l) => !Maisons.ContainsKey(l.Rang) && (l.Quartier != "village" || Site.Parties.Contains("village"));

        void Start()
        {
            ville = GetComponent<VilleDeMontagne>(); ville.Preparer(); ville.Ambiance.AltitudeDuSol = 275; ville.Ambiance.Appliquer(Saison.Hiver);
            long? remise = PassageALaCapitale.PrendreCelluleRemise(gameObject.scene.name); if (remise != null) cellule = remise.Value;
            else if (Array.IndexOf(Environment.GetCommandLineArgs(), PanneauLieu.ARGUMENT_CELLULE) >= 0) { cellule = PanneauLieu.LireCellule(Environment.GetCommandLineArgs(), cellule, out string erreur); if (erreur != null) { Manquer(erreur); return; } }
            if (!SaisonDeLaCite.Suspendues) { saison = gameObject.AddComponent<SaisonDeLaCite>(); saison.Suivre(port, ville.Ambiance); }
            int p = port; long c = cellule;
            lecture = Task.Run(() => { using (var sites = new ClientSite(p, DELAI)) using (var plans = new ClientPlan(p, DELAI)) return (sites.Lire(c), plans.Lire(c)); });
        }

        void Update()
        {
            if (Rangement != null) Entasser(ville.Ambiance.Actuelle.meules);
            if (fumees != null) { fumees.Fument = ville.Ambiance.Actuelle.feux; fumees.Brulent = Mathf.InverseLerp(0.08f, 0.45f, ville.Ambiance.Actuelle.fenetres); }
            if (lecture == null || !lecture.IsCompleted) return;
            var fini = lecture; lecture = null;
            if (fini.IsFaulted) { Manquer("cité : " + fini.Exception.GetBaseException().Message); return; }
            var (site, plan) = fini.Result;
            if (!site.Presente || plan.Plan == null) { Manquer(site.Absence ?? plan.Absence); return; }
            if (plan.Plan.Base == null) { Manquer("plan : la ville au premier jour n'est pas servie"); return; }
            Site = site.Donnees; Plan = plan.Plan; StartCoroutine(Surveiller(Batir()));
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
        void Manquer(string cause) { Absence = cause; Debug.LogError("CITÉ : " + cause, this); }

        static uint Graine(int rang, uint sel = 1) => math.max(1u, math.hash(new uint2((uint)rang + 1, sel)));
        public float Sol(float x, float z) => ville.Sol.Hauteur(x, z);
        float Sol(float2 p) => ville.Sol.Hauteur(p.x, p.y);
        static float2 P(Vector2 v) => new float2(v.x, v.y);

        // ---------- Dresser la cité ----------

        // Par tranches, pour que la fenêtre réponde : le terrain, puis les maisons, puis les ouvrages.
        IEnumerator Batir()
        {
            var batis = new List<LotDuSite>();
            foreach (var m in Plan.Base.Maisons)
            {
                if (m.Lot == null || m.Lot < 0 || m.Lot >= Site.Lots.Count) { Manquer("plan : maison sans lot du site"); yield break; }
                batis.Add(Site.Lots[(int)m.Lot]);
            }
            EtapeDeLaForteresse = Site.EtapeDeLaForteresse; EtapeDeLEnceinte = Site.EtapeDeLEnceinte;
            releve = ReliefDuSite.Faire(Site, batis); ville.Sol.Poser(releve.coin, releve.largeur, releve.hauteurs, ReliefDuSite.COTE, releve.masques, ReliefDuSite.COTE, releve.cultures);
            lointain = Enfant("Lointain").AddComponent<Lointain>(); lointain.Preparer(ville.reglages); lointain.Poser(releve.largeur / 2, Sol, Couvert);
            Enfant("Rivière").AddComponent<Riviere>().Poser(ville.reglages, Site.Eau, Site.LargeurDeLEau);
            yield return null;
            Boiser(batis);
            yield return null;
            double debut = Time.realtimeSinceStartupAsDouble;
            var voisins = new Voisinage(batis);
            foreach (var l in batis)
            {
                Maisons[l.Rang] = Maison(l, voisins);
                if (Time.realtimeSinceStartupAsDouble - debut > 0.03) { yield return null; debut = Time.realtimeSinceStartupAsDouble; }
            }
            foreach (var pont in Site.Ponts) Pont(new float2(pont.Milieu.x, pont.Milieu.y), pont.Milieu.z, pont.Cap, pont.Arches, Graine(pont.Arches, 5));
            Murailles(); yield return null;
            Forteresse(); yield return null;
            Terrasses(); Communs(); yield return null;
            Rocher(); yield return null;
            Clotures(batis, voisins); yield return null;
            Meubler(batis, voisins); yield return null;
            ville.RefaireLeCiel(COIN_DU_CIEL, COTE_DU_CIEL, 4096);
            // La première image est entière, à sa saison : ce que l'œil voit de près n'attend pas, et la date non plus.
            while (saison != null && saison.Date == null && saison.Absence == null) yield return null;
            ville.DetaillerIci(ville.vue.transform.position, ville.vue.fieldOfView);
            Batie = true;
        }

        GameObject Enfant(string nom) { var go = new GameObject(nom); go.transform.SetParent(transform, false); return go; }

        // ---------- Les maisons ----------

        // Qui touche qui : deux maisons mitoyennes partagent un coin de façade.
        public sealed class Voisinage
        {
            readonly Dictionary<int2, List<LotDuSite>> cases = new Dictionary<int2, List<LotDuSite>>();
            static int2 Case(Vector2 p) => (int2)math.floor(P(p));
            public Voisinage(List<LotDuSite> lots)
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

        public static FicheDeMaison Fiche(LotDuSite l, int niveau, Voisinage voisins, Func<float, float, float> sol)
        {
            float seuil = Seuil(l, sol); Vector2 n = l.VersLeFond * l.Profondeur, c = l.A + n, e = l.B + n;
            var f = new FicheDeMaison
            {
                graine = Graine(l.Rang), niveau = niveau, largeur = l.Largeur, profondeur = l.Profondeur, etages = l.Etages, pignonSurRue = l.Pignon,
                usage = l.Usage == "echoppe" ? UsageDeMaison.Echoppe : l.Usage == "etable" ? UsageDeMaison.Etable : UsageDeMaison.Logis, dosVisible = true,
                sol = new float4(sol(l.A.x, l.A.y), sol(l.B.x, l.B.y), sol(c.x, c.y), sol(e.x, e.y)) - seuil,
            };
            var g = voisins.Gauche(l); var d = voisins.Droite(l);
            if (g != null) f.voisinGauche = CompositionDeMaison.HauteurDuMur(g.Etages) + Seuil(g, sol) - seuil;
            if (d != null) f.voisinDroit = CompositionDeMaison.HauteurDuMur(d.Etages) + Seuil(d, sol) - seuil;
            return f;
        }

        static float Lacet(float2 d) => math.degrees(math.atan2(-d.y, d.x));
        Batiment Maison(LotDuSite l, Voisinage voisins) => ville.Elever(Fiche(l, l.Niveau, voisins, Sol), new Vector3(l.A.x, Seuil(l, Sol), l.A.y), Lacet(P(l.Vers)), "Maison " + l.Rang, true);

        // ---------- Les ouvrages ----------

        // Pose un ouvrage par le milieu de son emprise. Son sol est le plus bas de ses coins, à un pas près : il s'enterre un peu
        // plutôt que de flotter.
        Batiment Poser(MaisonComposee m, float2 milieu, float cap, string nom, float? niveau = null, float2? centre = null)
        {
            float2 c = centre ?? (m.emprise.xy + m.emprise.zw) / 2; var q = Quaternion.Euler(0, cap, 0); Vector3 o = new Vector3(milieu.x, 0, milieu.y) - q * new Vector3(c.x, 0, c.y);
            float4 sols = default; float4 e = m.emprise; float2[] coins = { e.xy, e.zy, e.xw, e.zw };
            for (int k = 0; k < 4; k++) { Vector3 p = o + q * new Vector3(coins[k].x, 0, coins[k].y); sols[k] = Sol(p.x, p.z); }
            float y = niveau ?? math.min(math.cmax(sols), math.csum(sols) / 4 + 0.4f);
            return ville.Elever(m, sols - y, new Vector3(o.x, y, o.z), cap, nom, true);
        }

        void Pont(float2 milieu, float niveau, float cap, int arches, uint graine) => Poser(Ouvrages.Pont(ville.Kit, graine, arches), milieu, cap, "Pont", niveau);

        // Un mur droit de `a` vers `b`, dehors à droite : des modules de trois mètres environ, chacun à la hauteur de son sol, par
        // ressauts d'un demi-mètre.
        void Courir(float2 a, float2 b, float debut, float fin, uint graine, bool hourdee, string nom)
        {
            murs.Add(new float4(a, b)); float2 d = math.normalize(b - a); float long_ = math.distance(a, b) - debut - fin; int n = (int)math.ceil(long_ / Ouvrages.COURTINE); if (long_ < 0.8f) return;
            float pas = long_ / n; float2 o = a + d * debut;
            float Haut(int k) { float2 p = o + d * (pas * (k + 0.5f)); return math.round(math.max(Sol(p), (Sol(p - d * pas / 2) + Sol(p + d * pas / 2)) / 2) * 2) / 2; }
            float y0 = Haut(0); var m = Ouvrages.Courtine(ville.Kit, n, graine, k => Haut(k) - y0, hourdee);
            var mur = ville.Elever(m, new float4(-1, -1, 0, 0), new Vector3(o.x, y0, o.y), Lacet(d), nom, true); mur.objet.transform.localScale = new Vector3(pas / Ouvrages.COURTINE, 1, 1);
        }

        // L'enceinte du bourg : une tour à chaque angle, une porte où une rue sort, un pan de mur entre deux.
        void Murailles()
        {
            if (EtapeDeLEnceinte == 0) return;
            var e = Site.Enceintes[EtapeDeLEnceinte - 1]; var c = e.Contour; float r = Ouvrages.RAYON_DE_TOUR * 0.6f; const float PORTE = 3.6f;
            bool EstPorte(int i) => e.Portes.Any(p => Vector2.Distance(p.ou, c[i]) < 1);
            for (int i = 0; i < c.Length; i++)
            {
                uint g = Graine(i, 40u + (uint)EtapeDeLEnceinte); float2 p = P(c[i]), avant = P(c[math.max(i - 1, 0)]), apres = P(c[math.min(i + 1, c.Length - 1)]), d = math.normalize(apres - avant);
                if (EstPorte(i)) Poser(Ouvrages.Porte(ville.Kit, g, 3, false, true), p - new float2(-d.y, d.x) * -1.4f, Lacet(d), "Porte " + i, Sol(p) + 0.05f);
                else Poser(Ouvrages.TourRonde(ville.Kit, g, 3 + (int)(g % 2), false, g % 5 != 0), p, Lacet(d), "Tour des murs " + i);
                if (i + 1 < c.Length) Courir(p, apres, EstPorte(i) ? PORTE : r, EstPorte(i + 1) ? PORTE : r, g + 7, false, "Mur " + i);
            }
        }

        // Un ouvrage du site, composé d'après sa sorte, et le milieu de son emprise dans son repère. Nul pour un mur, qui suit ses points.
        public static MaisonComposee Ouvrage(KitCharge kit, OuvrageDuSite o, uint graine, out float2? milieu)
        {
            milieu = null;
            switch (o.Sorte)
            {
                case "tour_carree": case "clocher": return Ouvrages.TourCarree(kit, graine, o.Travees, o.Niveaux, true, false);
                case "donjon": return Ouvrages.TourCarree(kit, graine, o.Travees, o.Niveaux, true, true);
                case "logis": milieu = new float2(o.Travees * KitDeMontagne.TRAVEE / 2, 3.75f); return Ouvrages.Logis(kit, graine, o.Travees, o.Niveaux, o.Tourelle);
                case "chapelle": case "eglise": return Ouvrages.Chapelle(kit, graine, o.Travees, true);
                case "tour_ronde": case "grosse_tour": return Ouvrages.TourRonde(kit, graine, o.Niveaux, o.Sorte == "grosse_tour", true);
                case "porte": milieu = new float2(3.75f, 3); return Ouvrages.Porte(kit, graine, o.Niveaux, o.Flanquee, true);
                case "pont": return Ouvrages.Pont(kit, graine, o.Arches);
                case "halle": return Ouvrages.Halle(kit, graine, o.Fermes);
                case "grenier": return Ouvrages.Grenier(kit, graine);
                case "four": return Ouvrages.Four(kit, graine);
                default: throw new InvalidOperationException("ouvrage inconnu du kit : " + o.Sorte);
            }
        }

        void Forteresse()
        {
            if (EtapeDeLaForteresse == 0) return;
            for (int i = 0; i < Site.Ouvrages.Count; i++)
            {
                var o = Site.Ouvrages[i]; if (!o.Tient(EtapeDeLaForteresse)) continue;
                uint g = Graine(i, 60); string nom = "Château " + o.Sorte + " " + i; float2 p = P(o.Milieu);
                if (o.Points == null)
                {
                    float? niveau = o.Sorte == "pont" ? Site.NiveauDeLaForteresse : o.Sorte == "porte" ? Sol(p) + 0.05f : (float?)null;
                    Poser(Ouvrage(ville.Kit, o, g, out var milieu), p, o.Cap, nom, niveau, milieu); continue;
                }
                bool Tenu(Vector2 v) => Site.Ouvrages.Any(t => t.Tient(EtapeDeLaForteresse) && (t.Sorte == "tour_ronde" || t.Sorte == "grosse_tour") && Vector2.Distance(t.Milieu, v) < 1);
                for (int k = 1; k + 1 < o.Points.Length; k++) if (!Tenu(o.Points[k])) Poser(Ouvrages.Pilier(ville.Kit, g + 30 + (uint)k), P(o.Points[k]), 0, nom + ".angle " + k);
                for (int k = 0; k + 1 < o.Points.Length; k++)
                {
                    // Une courtine s'arrête dans la tour ou le pilier qui tient son bout, à son bout sinon.
                    float Tour(Vector2 v) => Tenu(v) ? Ouvrages.RAYON_DE_TOUR * 0.6f : Array.IndexOf(o.Points, v) % (o.Points.Length - 1) != 0 ? 0.3f : -0.4f;
                    Courir(P(o.Points[k]), P(o.Points[k + 1]), Tour(o.Points[k]), Tour(o.Points[k + 1]), g + (uint)k, o.Hourdee, nom + "." + k);
                }
            }
        }

        static Vector2[] DehorsADroite(Vector2[] c)
        {
            float aire = 0; for (int i = 0; i < c.Length; i++) { Vector2 a = c[i], b = c[(i + 1) % c.Length]; aire += a.x * b.y - b.x * a.y; }
            return aire > 0 ? c : c.Reverse().ToArray();
        }

        // Le mur qui tient une terrasse, là où le sol dehors est plus bas qu'elle.
        void Terrasses()
        {
            foreach (var t in Site.Terrasses)
                for (int i = 0; i < t.Contour.Length; i++)
                {
                    var contour = DehorsADroite(t.Contour); float2 a = P(contour[i]), b = P(contour[(i + 1) % contour.Length]), d = math.normalize(b - a), dehors = new float2(d.y, -d.x); int n = (int)math.ceil(math.distance(a, b) / KitDeMontagne.TRAVEE), debut = -1;
                    for (int k = 0; k <= n; k++)
                    {
                        bool tient = k < n && Sol(a + d * ((k + 0.5f) * KitDeMontagne.TRAVEE) + dehors * 1.6f) < t.Niveau - 0.5f;
                        if (tient && debut < 0) debut = k;
                        if (tient || debut < 0) continue;
                        float2 o = a + d * (debut * KitDeMontagne.TRAVEE); int m = k - debut; debut = -1; foreach (float loin in new[] { 1f, 4f, 7f }) murs.Add(new float4(o + dehors * loin, o + dehors * loin + d * (m * KitDeMontagne.TRAVEE)));
                        var mur = ville.Elever(Ouvrages.Soutenement(ville.Kit, m, Graine(i, 80), _ => 0), new float4(-6, -6, 0, 0), new Vector3(o.x + dehors.x * 0.8f, t.Niveau + 0.12f, o.y + dehors.y * 0.8f), Lacet(d), "Terrasse " + i, true);
                        mur.objet.transform.rotation *= Quaternion.Euler(8, 0, 0); // du fruit : un mur qui retient la terre s'élargit au pied
                    }
                }
        }

        public static readonly string[] OBJETS = { "puits", "fontaine", "croix" }; // ce qui se pose tel que le kit le donne
        void Communs()
        {
            for (int i = 0; i < Site.Communs.Count; i++)
            {
                var o = Site.Communs[i]; uint g = Graine(i, 90); float2 p = P(o.Milieu); var ici = new Vector3(p.x, Sol(p), p.y);
                if (o.Sorte == "moulin") Moulin(o, g);
                else if (OBJETS.Contains(o.Sorte)) ville.Disposer(o.Sorte, ici, o.Cap, g % 7);
                else Poser(Ouvrage(ville.Kit, o, g, out var milieu), p, o.Cap, o.Nom, null, milieu);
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
        void Moulin(OuvrageDuSite o, uint graine)
        {
            var q = Quaternion.Euler(0, o.Cap, 0); const float W = 9, D = 7.5f; Vector3 coin = new Vector3(o.Milieu.x, 0, o.Milieu.y) - q * new Vector3(W / 2, 0, D / 2); float seuil = Sol(o.Milieu.x, o.Milieu.y) + 0.3f; float4 s = default;
            for (int k = 0; k < 4; k++) { Vector3 p = coin + q * new Vector3((k & 1) * W, 0, (k >> 1) * D); s[k] = Sol(p.x, p.z) - seuil; }
            var f = new FicheDeMaison { graine = graine, niveau = 2, largeur = W, profondeur = D, etages = 1, usage = UsageDeMaison.Logis, dosVisible = true, sol = s };
            ville.Elever(f, new Vector3(coin.x, seuil, coin.z), o.Cap, o.Nom, true);
            Vector3 roue = coin + q * new Vector3(W * 0.5f, 0, D + 0.75f); ville.Disposer("roue_de_moulin", new Vector3(roue.x, NiveauDeLEau(P(new Vector2(roue.x, roue.z))) + 1.55f, roue.z), o.Cap + 180, graine % 7);
        }

        // ---------- Les rochers ----------

        readonly List<float4> murs = new List<float4>(); // les pans d'enceinte et de courtine, d'un bout à l'autre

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
            var r = Enfant("Rochers").AddComponent<Rochers>(); r.Preparer(ville.reglages);
            r.Plaquer(Sol, Gene, new Vector2(Site.Coin.x, Site.Coin.y), releve.largeur, Graine(0, 70));
            var rive = new List<float2>(); var tirage = new Random(Graine(1, 70));
            for (int i = 0; i + 1 < Site.Eau.Length; i++)
            {
                float2 a = new float2(Site.Eau[i].x, Site.Eau[i].y), d = new float2(Site.Eau[i + 1].x, Site.Eau[i + 1].y) - a; if (math.cmax(math.abs(a)) > 700) continue;
                for (int k = 0; k < 5; k++) { float cote = tirage.NextBool() ? 1 : -1; rive.Add(a + d * tirage.NextFloat() + math.normalize(new float2(-d.y, d.x)) * cote * (Site.LargeurDeLEau / 2 + tirage.NextFloat(-1.6f, 3.2f))); }
            }
            r.Border(rive, Sol, Gene, Graine(2, 70)); Debug.Log("MONTAGNE : " + r.Nombre + " parois, " + ville.Foret.Nombre + " arbres");
        }

        // ---------- Les clôtures ----------

        // Autour des cours, là où aucune maison ne les ferme. Les clôtures d'un même carreau de ville se fondent ensemble.
        void Clotures(List<LotDuSite> batis, Voisinage voisins)
        {
            const float CARREAU = 40, T = KitDeMontagne.TRAVEE; var carreaux = new Dictionary<int2, Ouvrages.Composeur>(); var origines = new Dictionary<int2, float3>();
            foreach (var l in batis)
            {
                float reste = l.Fond - l.Profondeur; if (reste < 2.5f) continue;
                uint g = Graine(l.Rang, 21); if (g % 9 == 0) continue; // quelques cours restent ouvertes
                string sorte = l.Niveau == 1 ? g % 3 == 0 ? "perches" : "osier" : g % 4 == 0 ? "osier" : "pieux";
                float2 a = P(l.A), b = P(l.B), u = P(l.Vers), v = P(l.VersLeFond); float w = l.Largeur;
                void Ligne(float2 p, float2 q, int portillon)
                {
                    float long_ = math.distance(p, q); int n = math.max(1, (int)math.round(long_ / T)); float2 d = (q - p) / n; float angle = math.radians(Lacet(math.normalize(q - p)));
                    for (int k = 0; k < n; k++)
                    {
                        float2 o = p + d * k; var c = (int2)math.floor(o / CARREAU);
                        if (!carreaux.TryGetValue(c, out var f)) { float2 m = (new float2(c) + 0.5f) * CARREAU; origines[c] = new float3(m.x, Sol(m), m.y); carreaux[c] = f = new Ouvrages.Composeur(ville.Kit, Graine(c.x * 97 + c.y, 22), 1); }
                        float3 ici = new float3(o.x, math.min(Sol(o), Sol(o + d)), o.y) - origines[c]; float pente = math.abs(Sol(o + d) - Sol(o));
                        f.Poser(k == portillon ? "portillon" : "cloture_" + sorte + "_" + ((k + (int)g) & 1), ici + new float3(0, math.min(0.3f, pente * 0.4f), 0), angle, new float3(long_ / n / T, 1, 1));
                    }
                }
                // Le fond toujours ; un côté seulement s'il n'est pas déjà la clôture du voisin.
                float2 fa = a + v * (l.Fond - 0.15f), fb = b + v * (l.Fond - 0.15f); Ligne(fa, fb, g % 3 == 0 ? 1 : -1);
                var gauche = voisins.Gauche(l); if (gauche == null || gauche.Rang > l.Rang || gauche.Fond < l.Fond - 3) Ligne(a + v * (l.Profondeur + 0.1f), fa, -1);
                var droite = voisins.Droite(l); if (droite == null || droite.Rang > l.Rang || droite.Fond < l.Fond - 3) Ligne(fb, b + v * (l.Profondeur + 0.1f), -1);
            }
            foreach (var p in carreaux) { var m = p.Value.Finir(new float4(-CARREAU / 2, -CARREAU / 2, CARREAU / 2, CARREAU / 2), 1.2f, 1.5f); ville.Border(m, origines[p.Key], "Clôtures " + p.Key.x + " " + p.Key.y); }
        }
    }
}
