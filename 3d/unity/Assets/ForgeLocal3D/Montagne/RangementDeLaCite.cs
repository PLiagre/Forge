using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Un objet de la vie courante : sa pièce, sa place, et la raison qui l'y a mis.
    public struct Detail
    {
        public string piece, raison;
        public float3 ou;
        public float cap;      // en degrés, comme un lacet de Unity
        public float rayon;    // le sol qu'il prend
        public bool mural;     // pendu à un mur : la terre du sol ne le salit pas
        public float pente;    // ce que monte par mètre, le long de sa pièce, la terre que suit un bout de haie ou de rang
        public float taille;   // 1 étant celle de son modèle ; nulle vaut 1
        public bool friche;    // posé sur une parcelle vide, il s'en va quand on y bâtit
    }

    // Où un artisan travaille devant son atelier : sa place, vers où il regarde, et son lot.
    public struct Poste { public int lot; public float2 ou; public float cap; }

    // Range les objets de la vie courante là où leur usage les met : du bois près d'une porte, des sacs au grenier, des caisses au
    // marché, une meule dans la cour d'une étable. Rien ne se pose sur une maison, ni au milieu d'une rue, ni sur un autre objet ; et
    // une parcelle libre ne porte que sa friche. Tout vient du site et des maisons servies : le même jour, la même cité a les mêmes
    // objets.
    public sealed class RangementDeLaCite
    {
        public const float DEVANT = 0.95f;                // ce qu'une façade prend au plus sur sa rue
        const float MARGE_DE_LOT = 0.3f, VOIE = 1.35f;    // à une parcelle libre ; la demi-largeur qu'une charrette garde au milieu d'une rue

        public readonly List<Detail> Details = new List<Detail>();
        public readonly List<float3> Flammes = new List<float3>();
        public readonly List<Poste> Postes = new List<Poste>();

        readonly SiteLu site; readonly KitCharge kit; readonly IReadOnlyList<LotDuSite> batis; readonly HashSet<int> pris; readonly Func<LotDuSite, MaisonComposee> maison; readonly CiteDeMontagne.Voisinage voisins; readonly Func<float, float, float> sol;
        readonly Dictionary<int2, List<float3>> occupes = new Dictionary<int2, List<float3>>(); readonly Dictionary<int2, List<LotDuSite>> lots = new Dictionary<int2, List<LotDuSite>>(); readonly Dictionary<int2, List<float3>> voies = new Dictionary<int2, List<float3>>();
        const float CASE = 8;

        readonly IReadOnlyList<Scene> scenes;

        // `arbres` : les pieds des arbres que les objets évitent. `scenes` : ce que la ville a fait de ses terrains vides, et des parcelles
        // que personne n'a prises. `sentiers` : les traces qui vont de leurs portes aux rues ; on n'y pose rien non plus.
        public RangementDeLaCite(SiteLu site, KitCharge kit, IReadOnlyList<LotDuSite> batis, CiteDeMontagne.Voisinage voisins, Func<LotDuSite, MaisonComposee> maison, Func<float, float, float> sol, IEnumerable<float2> arbres, IReadOnlyList<Scene> scenes, Sentiers sentiers = null)
        {
            this.site = site; this.kit = kit; this.batis = batis; this.voisins = voisins; this.maison = maison; this.sol = sol; this.scenes = scenes; pris = new HashSet<int>(batis.Select(l => l.Rang));
            foreach (var l in site.Lots) { float2 a = P(l.A), b = P(l.B), v = P(l.VersLeFond) * l.Fond; float2 bas = math.min(math.min(a, b), math.min(a + v, b + v)) - 2, haut = math.max(math.max(a, b), math.max(a + v, b + v)) + 2; for (int2 c = Case(bas); c.x <= Case(haut).x; c.x++) for (c.y = Case(bas).y; c.y <= Case(haut).y; c.y++) Dans(lots, c).Add(l); }
            foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) { float2 a = new float2(r.Axe[i].x, r.Axe[i].y), b = new float2(r.Axe[i + 1].x, r.Axe[i + 1].y); int n = (int)math.ceil(math.distance(a, b)); for (int k = 0; k <= n; k++) { float2 p = math.lerp(a, b, k / (float)n); Dans(voies, Case(p)).Add(new float3(p, math.min(VOIE, r.LargeurM / 2 - 0.7f))); } }
            if (sentiers != null) foreach (var t in sentiers.Traces) for (int i = 0; i + 1 < t.Length; i++) foreach (float k in new[] { 0f, 0.5f }) { float2 p = math.lerp(t[i].ou, t[i + 1].ou, k); Dans(voies, Case(p)).Add(new float3(p, 0.5f)); }
            foreach (var p in arbres) Occuper(p, 0.5f);
            foreach (var c in site.Communs) if (c.Sorte == "puits" || c.Sorte == "fontaine" || c.Sorte == "croix") Occuper(P(c.Milieu), 1.9f);
        }

        // Cette place est prise : ce qui se range ensuite s'en écarte.
        public void Reserver(float2 p, float r) => Occuper(p, r);

        // `aTerre` : cet ouvrage du château est démonté, un autre monte à sa place.
        public RangementDeLaCite Ranger(int etapeDeLaForteresse, int etapeDeLEnceinte, Func<OuvrageDuSite, bool> aTerre = null)
        {
            Marche(); Reserves();
            if (etapeDeLEnceinte > 0) { Portes(site.Enceintes[etapeDeLEnceinte - 1]); Grimper(site.Enceintes[etapeDeLEnceinte - 1]); }
            if (etapeDeLaForteresse > 0) Chateau(o => o.Tient(etapeDeLaForteresse) && (aTerre == null || !aTerre(o)));
            foreach (var l in batis) { var m = maison(l); Facade(l, m); Cote(l, m); Cour(l, m); }
            Champs(); Amenager(etapeDeLEnceinte);
            return this;
        }

        // ---------- Ce qui est pris ----------

        static float2 P(UnityEngine.Vector2 v) => new float2(v.x, v.y);
        static int2 Case(float2 p) => (int2)math.floor(p / CASE);
        static List<T> Dans<T>(Dictionary<int2, List<T>> d, int2 c) { if (!d.TryGetValue(c, out var l)) d[c] = l = new List<T>(); return l; }
        static uint Graine(int rang, uint sel) => math.max(1u, math.hash(new uint2((uint)rang + 1, sel)));
        static float Cap(float2 d) => math.degrees(math.atan2(-d.y, d.x)); // le lacet qui met l'axe x de Unity le long de d

        void Occuper(float2 p, float r) => Dans(occupes, Case(p)).Add(new float3(p, r));

        // De combien un point est dans un rectangle posé sur la façade d'un lot, de la rue au fond ; négatif dehors.
        static float Enfoncement(LotDuSite l, float2 p, float debut, float fin)
        {
            float2 q = p - P(l.A); float x = math.dot(q, P(l.Vers)), z = math.dot(q, P(l.VersLeFond));
            return math.min(math.min(x, l.Largeur - x), math.min(z - debut, fin - z));
        }

        // Vrai si rien de ce qui est déjà rangé ne touche cette place.
        bool Degage(float2 p, float r) { for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) if (occupes.TryGetValue(Case(p) + new int2(i, j), out var o)) foreach (var q in o) if (math.distance(p, q.xy) < r + q.z) return false; return true; }

        // Vrai si un objet de rayon r tient là. `a` : le lot qui le porte, dont la maison peut le toucher. `adosse` : il tient dans la
        // largeur de sa façade, et ne touche donc pas les maisons voisines.
        public bool Tient(float2 p, float r, LotDuSite a = null, bool surLaVoie = false, bool adosse = false)
        {
            if (!Degage(p, r)) return false;
            if (!surLaVoie) for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) if (voies.TryGetValue(Case(p) + new int2(i, j), out var v)) foreach (var q in v) if (math.distance(p, q.xy) < r * 0.6f + q.z) return false;
            if (lots.TryGetValue(Case(p), out var ici)) foreach (var l in ici)
            {
                bool bati = pris.Contains(l.Rang); if (a != null && l.Rang == a.Rang || bati && adosse) continue;
                // Une parcelle libre n'appartient qu'à sa friche, et le devant de sa façade aussi ; une voisine bâtie garde sa maison et sa cour.
                if (Enfoncement(l, p, bati ? 0 : -MARGE_DE_LOT, l.Fond) > -(adosse ? 0.3f : r) - (bati ? 0 : MARGE_DE_LOT)) return false;
            }
            return true;
        }

        bool Mettre(string piece, float2 p, float cap, float r, string raison, LotDuSite a = null, bool surLaVoie = false, float assise = 0.3f, bool adosse = false)
        {
            if (!Tient(p, r, a, surLaVoie, adosse)) return false;
            Details.Add(new Detail { piece = piece, ou = new float3(p.x, Assise(p, assise), p.y), cap = cap, rayon = r, raison = raison }); Occuper(p, r); return true;
        }
        // Sur une pente, un objet s'enfonce d'un rien du côté haut plutôt que de flotter de l'autre.
        float Assise(float2 p, float r) => math.min(sol(p.x, p.y), math.min(math.min(sol(p.x - r, p.y), sol(p.x + r, p.y)), math.min(sol(p.x, p.y - r), sol(p.x, p.y + r))));

        void Pendre(string piece, float3 ou, float cap, string raison, float taille = 1) => Details.Add(new Detail { piece = piece, ou = ou, cap = cap, raison = raison, mural = true, taille = taille });

        const float CASSE = 0.6f; // au bord d'une terrasse ou d'un rocher, la terre casse : rien n'y tient
        // Un module, long d'une travée, suit la pente de la terre entre ses deux bouts.
        void Aligner(string piece, float2 ou, float cap, float rayon, string raison, bool friche = false)
        {
            var p = kit.Piece(kit.Rang(piece)); math.sincos(math.radians(cap), out float si, out float co); float2 d = new float2(co, -si), de = ou + d * p.bas.x, vers = ou + d * p.haut.x; float pente = (sol(vers.x, vers.y) - sol(de.x, de.y)) / (p.haut.x - p.bas.x), y = sol(de.x, de.y) - pente * p.bas.x;
            if (math.abs(y - sol(ou.x, ou.y)) > CASSE || math.abs(pente) > 1) return;
            Details.Add(new Detail { piece = piece, ou = new float3(ou.x, y, ou.y), cap = cap, rayon = rayon, raison = raison, pente = pente, friche = friche }); Occuper(ou, rayon);
        }

        void Eclairer(float3 ou, float cap, string raison)
        {
            Pendre("torche", ou, cap, raison); math.sincos(math.radians(cap), out float s, out float c); const float loin = -0.40f; // la flamme de `details.py`, devant son mur
            Flammes.Add(ou + new float3(loin * s, 0.62f, loin * c));
        }

        // ---------- Devant une maison ----------

        // Les bouts de façade où un objet ne bouche ni la porte, ni l'ouvrage d'une échoppe ou d'une étable.
        List<float2> Libres(LotDuSite l, MaisonComposee m, out float2 ouvrage)
        {
            ouvrage = new float2(-1, -1); var pleins = new List<float2> { new float2(m.porte.x - 0.8f, m.porte.x + 0.8f) };
            foreach (var p in m.poses) { string nom = kit.Piece(p.piece).nom; if (p.ou.z > 0.5f || !nom.StartsWith("rdc_", StringComparison.Ordinal) || !nom.EndsWith("_echoppe", StringComparison.Ordinal) && !nom.EndsWith("_etable", StringComparison.Ordinal)) continue; ouvrage = new float2(p.ou.x, p.ou.x + 2 * KitDeMontagne.TRAVEE * p.echelle.x); pleins.Add(ouvrage); }
            pleins.Sort((a, b) => a.x.CompareTo(b.x)); var libres = new List<float2>(); float x = 0.25f;
            foreach (var p in pleins) { if (p.x - x > 0.4f) libres.Add(new float2(x, p.x)); x = math.max(x, p.y); }
            if (l.Largeur - 0.25f - x > 0.4f) libres.Add(new float2(x, l.Largeur - 0.25f));
            return libres;
        }

        // Ce qui déborde sur la rue : les marchandises d'une boutique, ou ce que travaille un atelier.
        static readonly string[] MARCHANDISES = { "tonneau", "caisse_0", "caisse_1", "sac_0", "panier_0", "casier_0", "pots", "tonneau", "casier_1", "sac_1" };
        static readonly Dictionary<string, string[]> DEVANT_L_ATELIER = new Dictionary<string, string[]>
        {
            { "moulin", new[] { "sac_0", "sac_1", "sac_0", "panier_1" } }, { "four", new[] { "sac_0", "panier_1", "buches_1", "sac_1" } }, { "scierie", new[] { "buches_1", "outils", "caisse_0" } },
            { "forge", new[] { "outils", "roue_appuyee", "caisse_0", "tonneau", "seau" } }, { "tannerie", new[] { "tonneau", "tonneau", "seau", "panier_1" } }, { "tissage", new[] { "panier_1", "caisse_1", "panier_1", "tonneau" } },
        };

        // L'ouvrage d'un artisan, sorti devant sa porte : la pièce sur laquelle il travaille et son tour, la largeur de façade que prennent
        // la pièce et lui, et sa place à lui, comptée depuis la pièce : le long de la façade, puis vers le mur. Il regarde le long du mur,
        // vers la pièce. Sans pièce, il se tient là, tourné vers la rue.
        struct Etabli { public string piece; public float tour, avance; public float2 largeur, place; public bool profond; } // `profond` : il avance d'un mètre sur la rue, qui doit être large, et ne se retourne pas
        static readonly Dictionary<string, Etabli> ETABLIS = new Dictionary<string, Etabli>
        {
            { "forge", new Etabli { piece = "enclume", tour = 90, avance = 0.52f, largeur = new float2(-1.05f, 0.32f), place = new float2(-0.73f, 0) } },
            { "tannerie", new Etabli { piece = "chevalet_a_peaux", avance = 0.5f, largeur = new float2(-1.36f, 0.72f), place = new float2(-1.02f, 0) } },
            { "scierie", new Etabli { piece = "chevre", avance = 0.06f, largeur = new float2(-1.25f, 0.34f), place = new float2(-0.95f, -0.9f), profond = true } },
            { "four", new Etabli { piece = "billot_haut", avance = 0.55f, largeur = new float2(-1.28f, 0.34f), place = new float2(-0.96f, 0) } },
            { "tissage", new Etabli { avance = 0.5f, largeur = new float2(-0.38f, 0.38f) } },
        };

        // Sort l'ouvrage de l'atelier au plus près de sa porte, d'un côté ou de l'autre, si la rue en laisse la place.
        void Etablir(LotDuSite l, MaisonComposee m, List<float2> libres)
        {
            if (!l.Boutique || !ETABLIS.TryGetValue(l.Usage, out var e)) return; float2 a = P(l.A), u = P(l.Vers), v = P(l.VersLeFond); float porte = m.porte.x, w = e.largeur.y - e.largeur.x;
            foreach (var i in libres.Where(q => q.y - q.x >= w).OrderBy(q => math.abs(math.clamp(porte, q.x, q.y) - porte)).ToList())
                foreach (float sens in porte < i.x ? new[] { -1f, 1f } : new[] { 1f, -1f }) // l'artisan du côté de sa porte
                {
                    float2 bornes = sens > 0 ? e.largeur : new float2(-e.largeur.y, -e.largeur.x); float x = math.clamp(porte, i.x - bornes.x, i.y - bornes.y); float2 piece = a + u * x - v * e.avance, lui = piece + u * (e.place.x * sens) + v * e.place.y;
                    if (!Tient(piece, e.piece == null ? 0.3f : 0.42f, l, true, true) || e.piece != null && !Tient(lui, 0.3f, l, !e.profond, true)) continue;
                    if (e.piece != null && !Mettre(e.piece, piece, Cap(u) + (sens > 0 || e.profond ? e.tour : e.tour + 180), 0.42f, "atelier", l, true, 0.2f, true)) continue;
                    Occuper(lui, 0.32f); Postes.Add(new Poste { lot = l.Rang, ou = lui, cap = e.piece == null ? math.atan2(-v.x, -v.y) : math.atan2(u.x * sens, u.y * sens) });
                    libres.Remove(i); if (x + bornes.x - i.x > 0.35f) libres.Add(new float2(i.x, x + bornes.x)); if (i.y - x - bornes.y > 0.35f) libres.Add(new float2(x + bornes.y, i.y));
                    return;
                }
        }

        void Facade(LotDuSite l, MaisonComposee m)
        {
            var r = new Random(Graine(l.Rang, 31)); var libres = Libres(l, m, out float2 ouvrage); float2 a = P(l.A), u = P(l.Vers), v = P(l.VersLeFond); float cap = Cap(u); bool campagne = l.Quartier == "village" || l.Quartier == "faubourg";
            // Adosse un objet large de `w` à la façade, au plus près de `x` ; vrai s'il a trouvé sa place.
            bool Adosser(string piece, float w, float avance, float x, string raison, float tour = 0)
            {
                for (int k = 0; k < libres.Count; k++)
                {
                    var i = libres.OrderBy(q => math.abs(math.clamp(x, q.x, q.y) - x)).ElementAt(k); if (i.y - i.x < w) continue;
                    float c = math.clamp(x, i.x + w / 2, i.y - w / 2); if (!Mettre(piece, a + u * c - v * avance, cap + tour, w * 0.42f, raison, l, true, 0.25f, true)) continue;
                    libres.Remove(i); if (c - w / 2 - i.x > 0.35f) libres.Add(new float2(i.x, c - w / 2)); if (i.y - c - w / 2 > 0.35f) libres.Add(new float2(c + w / 2, i.y));
                    return true;
                }
                return false;
            }
            float porte = m.porte.x; Etablir(l, m, libres);
            switch (l.Boutique ? "boutique" : l.Usage)
            {
                case "boutique":
                {
                    // La marchandise déborde de l'échoppe : ce qui se vend se montre, et l'atelier montre ce qu'on y travaille.
                    float pres = ouvrage.x < 0 ? porte : ouvrage.x > porte ? ouvrage.x : ouvrage.y; string[] choix = DEVANT_L_ATELIER.TryGetValue(l.Usage, out var siens) ? siens : MARCHANDISES;
                    for (int k = r.NextInt(1, 4); k > 0; k--)
                    {
                        string p = choix[r.NextInt(choix.Length)]; bool appuye = p == "outils" || p == "roue_appuyee" || p.StartsWith("buches", StringComparison.Ordinal);
                        float w = appuye || p.StartsWith("casier", StringComparison.Ordinal) ? 1.25f : p == "pots" ? 1.05f : p.StartsWith("caisse", StringComparison.Ordinal) ? 0.9f : 0.66f;
                        Adosser(p, w, appuye ? 0.02f : p == "pots" || p.StartsWith("casier", StringComparison.Ordinal) ? 0.45f : 0.4f, pres, "échoppe", appuye ? 0 : p == "tonneau" ? r.NextFloat(0, 90) : r.NextFloat(-9, 9));
                    }
                    break;
                }
                case "etable":
                    Adosser(r.NextBool() ? "seau" : "sac_0", 0.6f, 0.36f, ouvrage.x < 0 ? porte : ouvrage.x, "étable", r.NextFloat(0, 90)); if (r.NextFloat() < 0.5f) Adosser("outils", 1.3f, 0.02f, l.Largeur / 2, "étable");
                    break;
            }
            // Un foyer se chauffe : son bois attend près de la porte, sauf chez le riche, qui le garde dans sa cour.
            if (!l.Boutique && r.NextFloat() < (l.Niveau == 3 ? 0.35f : 0.72f)) { if (!Adosser("buches_0", 1.85f, 0.02f, porte, "porte")) Adosser("buches_1", 1.25f, 0.02f, porte, "porte"); }
            if (r.NextFloat() < (campagne ? 0.4f : 0.22f)) Adosser("banc", 1.6f, 0.34f, porte, "porte");
            if (r.NextFloat() < 0.3f) Adosser("tonneau", 0.68f, 0.42f, porte > l.Largeur / 2 ? 0 : l.Largeur, "gouttière", r.NextFloat(0, 90));
            if (l.Niveau < 3 && r.NextFloat() < (campagne ? 0.22f : 0.08f)) Adosser("outils", 1.3f, 0.02f, l.Largeur / 2, "façade");
            if (r.NextFloat() < 0.07f) Adosser("roue_appuyee", 1.25f, 0.02f, l.Largeur / 2, "façade");
            if (r.NextFloat() < 0.12f) Adosser("seau", 0.5f, 0.4f, porte, "porte", r.NextFloat(0, 90));
        }

        // Contre un pignon que rien ne touche : ce qui y grimpe, puis l'échelle, le bois, une roue.
        void Cote(LotDuSite l, MaisonComposee m)
        {
            var r = new Random(Graine(l.Rang, 32)); if (l.Profondeur < 6) return;
            bool escalier = m.poses.Any(p => kit.Piece(p.piece).nom == "escalier_bois"), soigne = l.Classe == "nobles" || l.Classe == "clercs" || l.Classe == "marchands";
            foreach (bool gauche in new[] { true, false })
            {
                if ((gauche ? voisins.Gauche(l) : voisins.Droite(l)) != null || escalier) continue; float2 u = P(l.Vers) * (gauche ? -1 : 1), v = P(l.VersLeFond), coin = gauche ? P(l.A) : P(l.B); float cap = Cap(gauche ? -v : v); // le dos au mur
                float Pied(float2 mur) => math.min(sol(mur.x + u.x * 0.4f, mur.y + u.y * 0.4f), sol(mur.x + u.x * 0.9f, mur.y + u.y * 0.9f));
                // Le lierre ne prend pas de place par terre ; un espalier et une treille, si. Le riche les conduit, ailleurs ils viennent seuls.
                if (r.NextFloat() < (soigne ? 0.72f : l.Classe == "paysans" ? 0.55f : 0.42f))
                {
                    float t = r.NextFloat(), z = r.NextFloat(1.3f, l.Profondeur - 1.5f); float2 mur = coin + v * z + u * 0.02f; string piece = t < (soigne ? 0.34f : 0.12f) ? "espalier" : t < (soigne ? 0.5f : 0.24f) ? "treille" : "lierre_" + r.NextInt(2); float rayon = piece == "treille" ? 1 : 0.6f; bool lierre = piece.StartsWith("lierre", StringComparison.Ordinal);
                    if (lierre) for (int k = r.NextInt(1, 4); k > 0; k--) { Pendre("lierre_" + r.NextInt(2), new float3(mur.x, Pied(mur), mur.y), cap, "pignon", r.NextFloat(0.85f, 1.35f)); z += r.NextFloat(1.1f, 1.7f); if (z > l.Profondeur - 1) break; mur = coin + v * z + u * 0.02f; }
                    else if (Tient(mur + u * rayon, rayon, l)) { Details.Add(new Detail { piece = piece, ou = new float3(mur.x, Pied(mur), mur.y), cap = cap, rayon = rayon, raison = "pignon" }); Occuper(mur + u * rayon, rayon); }
                }
                if (r.NextFloat() > 0.62f) continue;
                {
                    float t = r.NextFloat(); string piece = t < 0.34f ? "echelle" : t < 0.72f ? "buches_0" : t < 0.84f ? "roue_appuyee" : "outils"; float rayon = piece == "echelle" ? 0.55f : piece == "buches_0" ? 0.9f : 0.65f, z = r.NextFloat(rayon + 0.6f, l.Profondeur - rayon - 0.4f); float2 mur = coin + v * z + u * 0.02f;
                    // Sa place se juge devant le mur ; il s'y appuie.
                    if (!Tient(mur + u * rayon, rayon, l)) continue; Details.Add(new Detail { piece = piece, ou = new float3(mur.x, Pied(mur), mur.y), cap = cap, rayon = rayon, raison = "pignon" }); Occuper(mur + u * rayon, rayon);
                }
            }
        }

        // ---------- Dans une cour ----------

        // Une chose qu'on garde chez soi : sa pièce, le sol qu'elle prend, la chance de l'y trouver, de combien elle tourne ; `dessins` : elle
        // en a autant, l'un d'eux se tire.
        readonly struct Bien { public readonly string piece; public readonly float rayon, chance, jeu; public readonly int dessins; public Bien(string piece, float rayon, float chance, float jeu = 180, int dessins = 0) { this.piece = piece; this.rayon = rayon; this.chance = chance; this.jeu = jeu; this.dessins = dessins; } }

        // Ce que chaque métier sort dans sa cour.
        static readonly Dictionary<string, Bien[]> DU_METIER = new Dictionary<string, Bien[]>
        {
            ["forge"] = new[] { new Bien("tas_de_charbon", 0.95f, 0.9f), new Bien("meule_a_aiguiser", 0.55f, 0.85f), new Bien("tonneau_d_eau", 0.42f, 0.8f), new Bien("pile_de_planches", 1.25f, 0.3f, 10) },
            ["tannerie"] = new[] { new Bien("cuve_de_tan", 1.05f, 0.95f), new Bien("cuve_de_tan", 1.05f, 0.8f), new Bien("peau_tendue_", 0.75f, 0.95f, 12, 2), new Bien("peau_tendue_", 0.75f, 0.8f, 12, 2), new Bien("chevalet_a_peaux", 0.8f, 0.5f) },
            ["scierie"] = new[] { new Bien("pile_de_troncs", 1.6f, 0.95f, 10), new Bien("pile_de_planches", 1.25f, 0.95f, 10), new Bien("pile_de_planches", 1.25f, 0.7f, 10) },
            ["tissage"] = new[] { new Bien("rame_a_drap_", 1.3f, 0.95f, 6, 3), new Bien("rame_a_drap_", 1.3f, 0.7f, 6, 3), new Bien("cuve_de_teinture_", 0.85f, 0.75f, 180, 3), new Bien("ballots", 0.85f, 0.4f, 12) },
            ["four"] = new[] { new Bien("buches_0", 0.95f, 0.95f, 8), new Bien("sacs_en_tas", 0.85f, 0.7f), new Bien("cuvier", 0.65f, 0.4f) },
            ["moulin"] = new[] { new Bien("sacs_en_tas", 0.85f, 0.8f), new Bien("mulet_bate", 1.25f, 0.5f) },
            ["echoppe"] = new[] { new Bien("tonneaux_en_pile", 1.15f, 0.5f, 12), new Bien("ballots", 0.85f, 0.5f, 12), new Bien("caisse_0", 0.46f, 0.6f), new Bien("caisse_1", 0.42f, 0.5f), new Bien("mulet_bate", 1.25f, 0.3f) },
            ["etable"] = new[] { new Bien("mangeoire", 1.1f, 0.6f, 14), new Bien("auge", 0.85f, 0.6f, 20), new Bien("vache_", 1.35f, 0.65f, 180, 3), new Bien("cheval_", 1.35f, 0.45f, 180, 2), new Bien("fumier", 1.15f, 0.75f, 20) },
        };

        // Et ce que chacun y garde selon son rang.
        static readonly Dictionary<string, Bien[]> DU_RANG = new Dictionary<string, Bien[]>
        {
            ["nobles"] = new[] { new Bien("carre_de_simples", 1.2f, 0.5f, 0), new Bien("banc_de_pierre", 0.75f, 0.7f, 12), new Bien("cheval_", 1.35f, 0.3f, 180, 2), new Bien("rosiers", 0.55f, 0.8f), new Bien("buis_boule", 0.5f, 0.7f), new Bien("buis_cone", 0.42f, 0.7f), new Bien("rosiers", 0.55f, 0.5f), new Bien("pigeons", 0.55f, 0.4f), new Bien("chien_", 0.5f, 0.3f, 180, 2) },
            ["marchands"] = new[] { new Bien("tonneaux_en_pile", 1.15f, 0.35f, 12), new Bien("mulet_bate", 1.25f, 0.25f), new Bien("ballots", 0.85f, 0.3f, 12), new Bien("banc", 0.75f, 0.35f, 12), new Bien("rosiers", 0.55f, 0.35f), new Bien("chat", 0.3f, 0.35f) },
            ["clercs"] = new[] { new Bien("carre_de_simples", 1.2f, 0.65f, 0), new Bien("banc_de_pierre", 0.75f, 0.6f, 12), new Bien("rosiers", 0.55f, 0.6f), new Bien("buis_boule", 0.5f, 0.5f), new Bien("chat", 0.3f, 0.3f), new Bien("pigeons", 0.55f, 0.3f) },
            ["artisans"] = new[] { new Bien("poulailler", 1, 0.35f, 20), new Bien("tonneau_d_eau", 0.42f, 0.5f), new Bien("cuvier", 0.65f, 0.35f), new Bien("tas_d_ordures", 0.85f, 0.18f), new Bien("chien_", 0.5f, 0.2f, 180, 2), new Bien("chat", 0.3f, 0.2f) },
            ["tanneurs"] = new[] { new Bien("peau_tendue_", 0.75f, 0.5f, 12, 2), new Bien("tas_d_ordures", 0.85f, 0.5f), new Bien("porc_", 0.8f, 0.35f, 180, 2), new Bien("tonneau_d_eau", 0.42f, 0.5f), new Bien("corbeaux", 0.65f, 0.35f) },
            ["petites gens"] = new[] { new Bien("soue", 1.4f, 0.3f, 8), new Bien("poulailler", 1, 0.5f, 20), new Bien("fumier", 1.15f, 0.3f, 20), new Bien("tas_d_ordures", 0.85f, 0.4f), new Bien("porc_", 0.8f, 0.4f, 180, 2), new Bien("chevre_0", 0.7f, 0.25f), new Bien("cuvier", 0.65f, 0.4f), new Bien("tonneau_d_eau", 0.42f, 0.5f) },
            ["paysans"] = new[] { new Bien("soue", 1.4f, 0.4f, 8), new Bien("poulailler", 1, 0.55f, 20), new Bien("fumier", 1.15f, 0.55f, 20), new Bien("colombier", 0.7f, 0.14f), new Bien("auge", 0.85f, 0.35f, 20), new Bien("porc_", 0.8f, 0.45f, 180, 2), new Bien("mouton_", 0.75f, 0.45f, 180, 3), new Bien("chevre_0", 0.7f, 0.3f), new Bien("oie_", 0.45f, 0.4f, 180, 2), new Bien("tonneau_d_eau", 0.42f, 0.45f) },
        };

        // D'abord le potager, si l'on y bêche ; puis le métier, le rang, et ce que toute maison a chez elle, dans la cour et au bout du jardin.
        void Cour(LotDuSite l, MaisonComposee m)
        {
            float debut = l.Profondeur + (CompositionDeMaison.Adossee(kit, m, l.Profondeur) ? 3.1f : 1.4f);
            float fin = l.Fond - 0.8f; if (fin - debut < 2) return;
            var r = new Random(Graine(l.Rang, 33)); float2 a = P(l.A), u = P(l.Vers), v = P(l.VersLeFond), potager = ReliefDuSite.Potager(l); float cap = Cap(u); bool campagne = l.Quartier == "village" || l.Quartier == "faubourg";
            var places = new List<float2>(); if (potager.y > 0) { places.Add(new float2(debut, potager.x + 0.3f)); if (fin - potager.y > 1.5f) places.Add(new float2(potager.y, fin)); Becher(l, potager, ref r); } else places.Add(new float2(debut, fin));
            bool Poser(string piece, float rayon, string raison, float tour, float tourne = 0)
            {
                for (int essai = 0; essai < 8; essai++)
                {
                    var q = places[r.NextInt(places.Count)]; float x0 = rayon + 0.5f, x1 = l.Largeur - rayon - 0.5f, z0 = q.x + rayon * 0.6f, z1 = q.y - rayon; if (x1 < x0) return false; if (z1 < z0) continue;
                    if (Mettre(piece, a + u * r.NextFloat(x0, x1) + v * r.NextFloat(z0, z1), cap + tour + r.NextFloat(-tourne, tourne), rayon, raison, l, false, math.min(0.8f, rayon * 0.6f))) return true;
                }
                return false;
            }
            void Garnir(Dictionary<string, Bien[]> dou, string qui) { if (dou.TryGetValue(qui, out var biens)) foreach (var b in biens) if (r.NextFloat() < b.chance) Poser(b.dessins > 0 ? b.piece + r.NextInt(b.dessins) : b.piece, b.rayon, "cour", 0, b.jeu); }
            Garnir(DU_METIER, l.Usage);
            if (campagne && (l.Usage == "etable" || l.Niveau == 1) && r.NextFloat() < 0.5f) Poser("meule", 1.7f, "cour", 0, 180);
            if (l.Usage == "etable" && r.NextFloat() < 0.45f) Poser(r.NextFloat() < 0.4f ? "charrette_de_foin" : "charrette", 1.75f, "étable", r.NextBool() ? 0 : 180, 22);
            if (l.Largeur > 5.6f && r.NextFloat() < (l.Niveau == 3 ? 0.22f : 0.4f)) Poser("linge", 2.25f, "cour", 0, 14);
            Garnir(DU_RANG, l.Classe);
            if (r.NextFloat() < 0.38f) Poser("billot", 0.95f, "cour", 0, 180);
            if (r.NextFloat() < 0.34f) Poser("buches_0", 0.95f, "cour", r.NextBool() ? 0 : 90, 8);
            if (r.NextFloat() < (l.Classe == "clercs" ? 0.4f : campagne ? 0.18f : 0.04f)) { float2 midi = new float2(0, -1); Poser("ruches", 1.05f, "cour", Cap(new float2(-midi.y, midi.x)) - cap); } // l'entrée au midi
            if (r.NextFloat() < 0.2f) Poser("brouette", 0.9f, "cour", 0, 180);
            if (l.Usage == "etable" && r.NextFloat() < 0.5f) Poser("foin", 1.0f, "étable", 0, 180);
            if (r.NextFloat() < 0.28f) Poser("tonneau", 0.4f, "cour", 0, 45);
            if (r.NextFloat() < 0.1f) Poser("pots", 0.55f, "cour", 0, 90);
            if (l.Classe != "nobles" && r.NextFloat() < (campagne ? 0.7f : 0.4f)) for (int k = 0, n = r.NextInt(2, 6); k < n; k++) Poser(k == 1 ? "coq" : "poule_" + r.NextInt(2), 0.3f, "cour", 0, 180);
        }

        // Les planches d'un potager courent du seuil vers le fond, un légume après l'autre ; l'une d'elles manque : c'est l'allée.
        void Becher(LotDuSite l, float2 potager, ref Random r)
        {
            const float PLANCHE = 1.42f; float2 a = P(l.A), u = P(l.Vers), v = P(l.VersLeFond); float x0 = 1, x1 = l.Largeur - 1, cap = Cap(u) + 90; int n = 1 + (int)math.floor((x1 - x0) / PLANCHE), allee = n > 2 ? r.NextInt(n) : -1, long_ = (int)math.floor((potager.y - potager.x - 1) / KitDeMontagne.TRAVEE); bool riche = l.Classe == "nobles" || l.Classe == "clercs" || l.Classe == "marchands";
            for (int c = 0; c < n; c++)
            {
                if (c == allee) continue; float x = n == 1 ? (x0 + x1) / 2 : math.lerp(x0, x1, c / (n - 1f)); string legume = ScenesDeLaCite.Legume(ref r, riche);
                for (int k = 0; k < long_; k++)
                {
                    if (r.NextFloat() < 0.24f) legume = ScenesDeLaCite.Legume(ref r, riche); float2 p = a + u * x + v * (potager.x + 0.7f + (k + 0.5f) * KitDeMontagne.TRAVEE); if (r.NextFloat() < 0.07f || !Tient(p, 0.6f, l)) continue; Aligner(legume, p, cap, 0.62f, "potager");
                }
            }
        }

        // ---------- Le marché, les réserves ----------

        // Deux rangées d'étals le long des grands côtés de la place, tournés vers le milieu ; les réserves derrière et sous la halle.
        void Marche()
        {
            var r = new Random(Graine(1, 34)); var place = site.Place.Select(P).ToArray(); if (place.Length < 4) return;
            var halle = site.Communs.FirstOrDefault(c => c.Sorte == "halle"); const float PAS = 3.35f, RETRAIT = 6.3f, RAYON = 1.45f;
            var bords = Enumerable.Range(0, place.Length).Select(i => (a: place[i], b: place[(i + 1) % place.Length])).OrderByDescending(c => math.distance(c.a, c.b)).Take(2).ToArray(); float2 milieu = place.Aggregate(default(float2), (s, p) => s + p) / place.Length;
            foreach (var (a, b) in bords)
            {
                float2 d = math.normalize(b - a), dedans = new float2(-d.y, d.x); if (math.dot(milieu - a, dedans) < 0) dedans = -dedans;
                float2 u = new float2(dedans.y, -dedans.x); float cap = Cap(u) + 180; // l'acheteur du côté du milieu
                float n = math.floor((math.distance(a, b) - 12) / PAS);
                for (int k = 0; k < n; k++)
                {
                    float2 p = a + d * (7.5f + k * PAS) + dedans * RETRAIT; if (k % 5 == 4 || r.NextFloat() < 0.12f || PresDUnCommun(p, 2.6f) || PresDUneEntree(p, 1.7f)) continue; // un passage entre deux groupes
                    if (!Mettre("etal_" + r.NextInt(0, 4), p, cap + r.NextFloat(-3, 3), RAYON, "marché", null, true, 0.8f)) continue;
                    float2 dos = p - dedans * 1.75f; string[] reserves = { "casier_0", "tonneau", "caisse_0", "panier_1", "casier_1", "sac_0", "caisse_1", "sac_1" };
                    for (int q = r.NextInt(1, 4); q > 0; q--) { string piece = reserves[r.NextInt(reserves.Length)]; Mettre(piece, dos + d * r.NextFloat(-1.1f, 1.1f) - dedans * r.NextFloat(0, 0.5f), r.NextFloat(0, 360), piece.StartsWith("casier", StringComparison.Ordinal) ? 0.62f : 0.4f, "marché", null, true); }
                }
            }
            if (halle != null)
            {
                math.sincos(math.radians(halle.Cap), out float s, out float c); float2 x = new float2(c, -s), z = new float2(s, c), o = P(halle.Milieu); float demi = halle.Fermes * 1.5f; // z suit la halle
                for (int f = 0; f < halle.Fermes; f++)
                    foreach (float cote in new[] { -3.1f, 3.1f })
                        for (int q = 0; q < 2; q++)
                        {
                            string[] vrac = { "sac_0", "casier_0", "tonneau", "sac_1", "caisse_0", "casier_1", "panier_0", "pots" }; string piece = vrac[r.NextInt(vrac.Length)]; if (r.NextFloat() < 0.18f) continue;
                            Mettre(piece, o + x * (cote + r.NextFloat(-0.4f, 0.4f)) + z * (-demi + f * 3 + 0.9f + q * 1.25f + r.NextFloat(-0.15f, 0.15f)), r.NextFloat(0, 360), piece.StartsWith("casier", StringComparison.Ordinal) ? 0.6f : piece == "pots" ? 0.55f : 0.36f, "halle", null, true);
                        }
                Mettre("charrette", o + z * (demi + 3.4f), Cap(x) + 12, 1.7f, "halle", null, true, 0.8f);
            }
            for (int k = 0; k < 3; k++) { float2 p = milieu + new float2(r.NextFloat(-40, 40), r.NextFloat(-6, 6)); if (!PresDUnCommun(p, 2.4f) && !PresDUneEntree(p, 2)) Mettre(k == 0 ? "charrette_de_foin" : "charrette", p, r.NextFloat(0, 360), 1.8f, "marché", null, true, 0.8f); }
        }

        bool PresDUnCommun(float2 p, float marge)
        {
            foreach (var c in site.Communs)
            {
                float2 q = p - P(c.Milieu); math.sincos(math.radians(c.Cap), out float s, out float co); float2 l = math.abs(new float2(q.x * co - q.y * s, q.x * s + q.y * co));
                float2 demi = c.Sorte == "halle" ? new float2(4.5f, c.Fermes * 1.5f) : c.Sorte == "eglise" ? new float2(4.5f, c.Travees * 1.5f + 3) : c.Sorte == "clocher" ? new float2(c.Travees * 0.75f) : c.Sorte == "grenier" ? new float2(2.6f, 3) : new float2(1.5f);
                if (math.all(l < demi + marge)) return true;
            }
            return false;
        }

        // Dans le passage que garde une rue qui débouche sur la place, à `marge` près.
        bool PresDUneEntree(float2 p, float marge)
        {
            var place = site.Place.Select(P).ToArray();
            foreach (var r in site.Rues)
            {
                float2 a = new float2(r.Axe[0].x, r.Axe[0].y), d = math.normalize(a - new float2(r.Axe[1].x, r.Axe[1].y)); if (!Dedans(place, a) && Bord(place, a) > 3) continue;
                float t = math.dot(p - a, d); if (t > -2 && t < 15 && math.distance(p, a + d * t) < r.LargeurM / 2 + marge) return true;
            }
            return false;
        }

        // Le grain au grenier et au moulin, le bois au four.
        void Reserves()
        {
            for (int i = 0; i < site.Communs.Count; i++)
            {
                var c = site.Communs[i]; if (c.Sorte != "grenier" && c.Sorte != "moulin" && c.Sorte != "four") continue;
                var r = new Random(Graine(i, 35)); math.sincos(math.radians(c.Cap), out float s, out float co); float2 x = new float2(co, -s), z = new float2(s, co), o = P(c.Milieu); float devant = c.Sorte == "moulin" ? -3.75f : c.Sorte == "grenier" ? -2.7f : -1.75f; // la porte regarde vers -z
                if (c.Sorte == "four") { Mettre("buches_0", o + x * 2.35f + z * devant, c.Cap + 90, 0.8f, "four", null, true); Mettre("panier_1", o - x * 1.7f + z * (devant - 0.2f), 0, 0.35f, "four", null, true); Mettre("buches_1", o - x * 2.5f + z * (devant + 1.2f), c.Cap - 90, 0.6f, "four", null, true); continue; }
                if (c.Sorte == "moulin")
                {
                    // On entre et on sort du moulin : sa porte et trois pas devant elle restent libres.
                    float seuil = CompositionDeMaison.Composer(kit, CiteDeMontagne.FicheDuMoulin(c, Graine(i, 90), sol, out var coin)).porte.x; foreach (float pas in new[] { 0.6f, 1.7f, 2.8f }) Occuper(new float2(coin.x, coin.z) + x * seuil - z * pas, 0.7f);
                }
                else foreach (float cote in new[] { -0.6f, 0.6f }) Occuper(o + x * cote + z * (devant - 1.3f), 0.32f); // là où l'on pèse le grain
                for (int k = 0; k < 7; k++) Mettre("sac_" + (k & 1), o + x * ((k % 4) * 0.62f - 2.1f + r.NextFloat(-0.06f, 0.06f)) + z * (devant - 0.35f - (k / 4) * 0.6f), r.NextFloat(0, 360), 0.27f, c.Sorte, null, true);
                Mettre("tonneau", o + x * 1.9f + z * (devant - 0.4f), 0, 0.4f, c.Sorte, null, true); Mettre("caisse_0", o + x * 2.75f + z * (devant - 0.3f), c.Cap, 0.45f, c.Sorte, null, true);
                float place = r.NextFloat(-0.5f, 1.5f), tour = c.Cap + 90 + r.NextFloat(-10, 10); foreach (float ecart in new[] { 0, 2.6f, -2.6f, 4 }) if (Mettre("charrette", o + x * (place + ecart) + z * (devant - 4), tour, 2.2f, c.Sorte, null, false, 0.8f)) break;
            }
        }

        // ---------- Les portes et le château ----------

        // De part et d'autre de chaque porte, une torche ; au-dessus, la croix de Savoie, dehors et dedans.
        void Portes(EnceinteDuSite e)
        {
            for (int i = 0; i < e.Contour.Length; i++)
            {
                if (!e.Portes.Any(p => UnityEngine.Vector2.Distance(p.ou, e.Contour[i]) < 1)) continue;
                float2 p0 = P(e.Contour[i]), d = math.normalize(P(e.Contour[math.min(i + 1, e.Contour.Length - 1)]) - P(e.Contour[math.max(i - 1, 0)])), milieu = p0 - new float2(-d.y, d.x) * -1.4f; Parer(milieu, Cap(d), sol(p0.x, p0.y) + 0.05f, false, "porte des murs");
            }
        }
        void Parer(float2 milieu, float cap, float y, bool flanquee, string raison)
        {
            math.sincos(math.radians(cap), out float s, out float c); float2 x = new float2(c, -s), z = new float2(s, c);
            foreach (int face in new[] { -1, 1 }) // dehors, puis dedans
            {
                float2 mur = milieu + z * (3.02f * face); float tour = face < 0 ? cap : cap + 180;
                Pendre("etendard", new float3(mur.x, y + 8.4f, mur.y), tour, raison);
                // Deux tours rondes cachent la face du dehors : les torches vont sur elles, tournées vers le passage.
                bool rondes = flanquee && face < 0;
                foreach (float cote in new[] { -1f, 1f }) { float2 q = mur + (rondes ? x * (cote * 3.68f) - z * 1.86f : x * (cote * 2.75f)); Eclairer(new float3(q.x, y + 2.35f, q.y), rondes ? tour + cote * 30 : tour, raison); }
            }
        }

        void Chateau(Func<OuvrageDuSite, bool> debout)
        {
            for (int i = 0; i < site.Ouvrages.Count; i++)
            {
                var o = site.Ouvrages[i]; if (!debout(o) || o.Points != null) continue;
                var m = CiteDeMontagne.Ouvrage(kit, o, 1, out float2? centre); float2 k = centre ?? (m.emprise.xy + m.emprise.zw) / 2, p = P(o.Milieu); math.sincos(math.radians(o.Cap), out float s, out float c); float2 x = new float2(c, -s), z = new float2(s, c); float y = site.NiveauDeLaForteresse;
                float2 Local(float a, float b) => p + x * (a - k.x) + z * (b - k.y); // un point du repère de l'ouvrage
                switch (o.Sorte)
                {
                    case "tour_carree": case "donjon":
                    {
                        float w = o.Travees * KitDeMontagne.TRAVEE, mur = o.Niveaux * 3; float2 faite = Local(w / 2, w / 2);
                        Details.Add(new Detail { piece = "drapeau", ou = new float3(faite.x, y + mur + kit.Piece(kit.Rang("pavillon_" + o.Travees)).haut.y - 0.5f, faite.y), cap = SensDuVent, raison = "château", mural = true });
                        for (int f = 0; f < 4; f++) { float2 q = f == 0 ? Local(w / 2, -0.03f) : f == 1 ? Local(w + 0.03f, w / 2) : f == 2 ? Local(w / 2, w + 0.03f) : Local(-0.03f, w / 2); Pendre("etendard", new float3(q.x, y + mur - 1.7f, q.y), o.Cap - 90 * f, "château"); }
                        break;
                    }
                    case "logis":
                        foreach (float cote in new[] { -1.15f, 1.15f }) { float2 q = Local(m.porte.x + cote, -0.02f); Eclairer(new float3(q.x, y + 2.3f, q.y), o.Cap, "château"); }
                        Mettre("buches_0", Local(m.porte.x + (m.porte.x > m.emprise.z / 2 ? -3.2f : 3.2f), -0.04f), o.Cap, 0.8f, "château", null, true); Mettre("tonneau", Local(0.9f, -0.6f), 0, 0.4f, "château", null, true); Mettre("tonneau", Local(1.65f, -0.55f), 40, 0.4f, "château", null, true); Mettre("caisse_0", Local(2.6f, -0.6f), o.Cap, 0.45f, "château", null, true);
                        Mettre("charrette_de_foin", Local(m.emprise.z * 0.62f, -7.5f), o.Cap + 62, 1.8f, "château", null, true, 0.8f); Mettre("foin", Local(m.emprise.z * 0.4f, -8.2f), 0, 1.0f, "château", null, true, 0.6f); Mettre("puits", Local(m.emprise.z * 0.15f, -9.5f), o.Cap + 20, 1.5f, "château", null, true);
                        break;
                    case "porte": Parer(p, o.Cap, sol(p.x, p.y) + 0.05f, o.Flanquee, "château"); break;
                }
            }
        }
        // Une étoffe au bout d'une hampe file dans le lit du vent, le même que celui des shaders.
        static readonly float SensDuVent = Cap(new float2(Ambiance.VENT_X, Ambiance.VENT_Z));

        // ---------- Les terrains vides ----------

        // Les scènes se posent en dernier, chacune d'un bloc : ce qui était là avant, un chantier, un puits, un tas de pierres, y garde sa
        // place, et l'objet qui le toucherait manque. Une cabane adossée à un mur que la ville a démonté s'en va avec lui.
        void Amenager(int etapeDeLEnceinte)
        {
            var debout = etapeDeLEnceinte > 0 ? site.Enceintes[etapeDeLEnceinte - 1].Contour.Select(P).ToArray() : Array.Empty<float2>();
            foreach (var s in scenes)
            {
                if (s.mur is (float2 a, float2 b)) { int k = Array.IndexOf(debout, a); if (k < 0 || k + 1 >= debout.Length || !debout[k + 1].Equals(b)) continue; }
                bool friche = s.lot >= 0; var ici = s.choses.Where(c => friche ? Degage(c.ou, c.rayon) : Tient(c.ou, c.rayon, null, true)).ToList(); // une friche est chez elle dans sa parcelle
                foreach (var c in ici)
                {
                    if (c.module) { Aligner(c.piece, c.ou, c.cap, c.rayon, s.sorte, friche); continue; }
                    float assise = Assise(c.ou, math.min(0.8f, c.rayon * 0.55f)); if (sol(c.ou.x, c.ou.y) - assise > CASSE) continue;
                    Details.Add(new Detail { piece = c.piece, ou = new float3(c.ou.x, assise, c.ou.y), cap = c.cap, rayon = c.rayon, raison = s.sorte, friche = friche }); Occuper(c.ou, c.rayon);
                }
            }
        }

        // Le lierre prend au mur de la ville par longues touffes, sur sa face du dedans surtout ; il laisse voir ses tours et ses portes.
        void Grimper(EnceinteDuSite e)
        {
            var r = new Random(Graine(2, 37));
            for (int i = 0; i + 1 < e.Contour.Length; i++)
            {
                float2 a = P(e.Contour[i]), b = P(e.Contour[i + 1]), d = math.normalize(b - a), dedans = new float2(-d.y, d.x); float long_ = math.distance(a, b);
                for (float x = 5.4f; x < long_ - 5.4f; x += 1.7f) foreach (bool dehors in new[] { false, true })
                    {
                        float2 q = a + d * x; float touffe = noise.snoise(q * 0.045f + (dehors ? 40 : 0)) + 0.35f * noise.snoise(q * 0.27f), t = r.NextFloat(), taille = r.NextFloat(0.9f, 1.25f) + 0.55f * math.saturate(touffe); int dessin = r.NextInt(2); if (touffe < (dehors ? 0.5f : 0.08f) || t > 0.86f) continue;
                        float2 mur = q + dedans * (dehors ? 0 : Ouvrages.EPAISSEUR), pied = mur + dedans * (dehors ? -0.5f : 0.5f); Pendre("lierre_" + dessin, new float3(mur.x, sol(pied.x, pied.y) - 0.1f, mur.y), Cap(dehors ? d : -d), "murs", taille);
                    }
            }
        }

        // ---------- Les champs moissonnés ----------

        void Champs()
        {
            for (int i = 0; i < site.Champs.Count; i++)
            {
                var c = site.Champs[i]; if (c.Culture != "chaume" && c.Culture != "pre") continue; var r = new Random(Graine(i, 36)); var q = c.Contour.Select(P).ToArray(); float2 bas = q.Aggregate(math.min), haut = q.Aggregate(math.max);
                for (int k = 0, mises = 0; k < 60 && mises < 5; k++) { float2 p = r.NextFloat2(bas, haut); if (Dedans(q, p) && Bord(q, p) > 3 && Bord(q, p) < 14 && Mettre("meule", p, r.NextFloat(0, 360), 4.5f, "champ", null, false, 1)) mises++; }
            }
        }
        static bool Dedans(float2[] c, float2 p) { bool d = false; for (int i = 0, j = c.Length - 1; i < c.Length; j = i++) if (c[i].y > p.y != c[j].y > p.y && p.x < (c[j].x - c[i].x) * (p.y - c[i].y) / (c[j].y - c[i].y) + c[i].x) d = !d; return d; }
        static float Bord(float2[] c, float2 p) { float m = 1e9f; for (int i = 0, j = c.Length - 1; i < c.Length; j = i++) { float2 e = c[i] - c[j]; m = math.min(m, math.distance(p, c[j] + e * math.saturate(math.dot(p - c[j], e) / math.lengthsq(e)))); } return m; }
    }
}
