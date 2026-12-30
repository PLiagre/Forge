using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Une chose d'une scène : sa pièce, sa place, son lacet en degrés. `rayon` : le sol qu'elle prend. `module` : un bout de rang ou de
    // clôture, long d'une travée, qui suit la pente de la terre.
    public struct Chose { public string piece; public float2 ou; public float cap, rayon; public bool module; }

    // Un arbre : son pied, son espèce, sa taille, 1 étant celle de son modèle.
    public struct Pied { public string espece; public float2 ou; public float taille; }

    // L'escalier de pierre qu'on a taillé dans une berge. `haut` : le bord de son palier, au ras du chemin, à la hauteur `niveau` ; il
    // descend vers `vers`, jusqu'à la terre `bas`. Ses marches sont celles de la pièce `escalier_de_berge`, dans rues.py.
    public struct Descente
    {
        public const string PIECE = "escalier_de_berge";
        public const float MARCHE = 0.2f, PENTE = 0.625f, DEMI = 0.85f, JOUE = 0.36f, PALIER = 0.95f, DEHORS = DEMI + JOUE; // la hauteur d'une marche ; ce qu'on descend par mètre ; la demi-largeur où l'on passe, l'épaisseur de ses murs ; ce qu'il prend au chemin
        public float2 haut, vers; public float niveau, bas;
        public float Longueur => 0.19f + (niveau - bas) / PENTE;
        // Où l'on est dans l'escalier : à droite de son milieu, en avant de son bord.
        float2 Dans(float2 p) { float2 q = p - haut; return new float2(math.dot(q, new float2(vers.y, -vers.x)), math.dot(q, vers)); }
        // Les pieds suivent les marches ; faux hors de l'escalier.
        public bool Porte(float2 p, out float hauteur) { float2 q = Dans(p); hauteur = niveau - PENTE * math.max(0, q.y - 0.03f); return math.abs(q.x) < DEMI && q.y > -PALIER && q.y < Longueur; }
        // Ses deux murs, la borne de leur tête comprise.
        public IEnumerable<Emprise> Joues() { foreach (float s in new[] { -DEHORS, DEMI }) yield return new Emprise { origine = haut, sens = new float2(vers.y, -vers.x), bornes = new float4(s, -0.49f, s + JOUE, Longueur) }; }
        // Ce qu'on creuse pour lui : la terre passe sous ses marches.
        public ReliefDuSite.Aire Aire => new ReliefDuSite.Aire { coin = haut - new float2(vers.y, -vers.x) * DEHORS, sens = new float2(vers.y, -vers.x), largeur = 2 * DEHORS, fond = Longueur, passage = 0.95f, niveau = niveau, pente = PENTE };
    }

    // Un bout de terre libre que les gens d'un quartier ont pris : un potager, un étendage, un cimetière. `sens` court le long de son
    // devant ; son fond est à la gauche de `sens`. `mur` : le pan d'enceinte auquel il s'adosse. `lot` : la parcelle vide qu'il occupe en
    // attendant qu'on y bâtisse, ou −1. `closAGauche`, `closADroite` : le mur ou la clôture du voisin la ferme déjà de ce côté.
    // `niveau` : on y a aplani la terre, à cette hauteur. `descente` : on y vient du chemin par un escalier.
    public sealed class Scene
    {
        public string sorte, classe; public int zone, lot = -1; public bool closAGauche, closADroite, close; public float2 coin, sens; public float largeur, fond, passage, labour, porte; public float? niveau; public Descente? descente; public uint graine; public (float2 a, float2 b)? mur;
        public readonly List<Chose> choses = new List<Chose>(); public readonly List<Pied> arbres = new List<Pied>();
        public float2 VersLeFond => new float2(-sens.y, sens.x);
        public float2 Ici(float x, float z) => coin + sens * x + VersLeFond * z;
        public float2 Milieu => Ici(largeur / 2, fond / 2);
        public float2 Seuil => descente.HasValue ? descente.Value.haut : mur.HasValue ? Ici(porte, fond + 0.9f) : Ici(porte, -0.9f); // par où l'on y entre ; contre un mur, par l'autre côté
        public IEnumerable<ReliefDuSite.Aire> Aires { get { yield return Aire; if (descente.HasValue) yield return descente.Value.Aire; } }
        public ReliefDuSite.Aire Aire => new ReliefDuSite.Aire { coin = coin, sens = sens, largeur = largeur, fond = fond, passage = passage, labour = labour, niveau = niveau ?? 0, talus = niveau.HasValue ? 2.4f : 0 };
    }

    // Ce que la ville a fait de ses terrains vides. Entre les cours et les murs, au cœur des îlots, autour des faubourgs, chaque quartier
    // y met ce dont il vit : le noble son jardin, le clerc ses simples et ses tombes, le tanneur ses cuves, le tisserand ses rames, le
    // pauvre sa cabane au pied du mur. Tout vient du site seul : le même site a toujours les mêmes scènes, et aucune n'occupe une
    // parcelle libre, une rue, ni la place d'un ouvrage à venir.
    public sealed partial class ScenesDeLaCite
    {
        const float LARGE = 30, LONG = 24, PAS = KitDeMontagne.TRAVEE, ALLEE = 1.2f; // la plus grande scène ; entre deux scènes, on passe
        const float PRES_DES_MAISONS = 46;                                           // hors les murs, la campagne commence au-delà

        public readonly List<Scene> Scenes = new List<Scene>();
        public readonly List<Pied> Arbres = new List<Pied>();   // ceux que personne n'a mis dans une scène
        public readonly SolLibre Reste;                          // le sol que les scènes ont laissé
        public readonly Sentiers Sentiers;                       // de leurs portes aux rues

        readonly SiteLu site; readonly Cadrage cadrage; readonly float2[][] zones; readonly float2[] foyers; readonly Dictionary<(int, string), int> compte = new Dictionary<(int, string), int>();

        // Où une scène pourrait commencer : le milieu de son devant, le sens de ce devant, le pan de mur derrière elle.
        struct Germe { public float2 ou, sens; public int zone; public (float2, float2)? mur; public int rang; public uint hasard; }

        // Une façon d'occuper un terrain : ses mesures, la pente qu'elle souffre, combien un quartier en a, à quelle distance de sa
        // pareille ; ce qu'on y foule, ce qu'on y bêche ; et ce qu'on y met.
        sealed class Genre
        {
            public string nom; public float2 min, max; public float pente = 0.22f, passage, labour, ecart; public int fois = 4; public bool auMur; public Action<Atelier> meubler;
        }

        // `habite` : le lot porte une maison au premier jour ; seuls ceux-là ont des voisins qui jardinent.
        public ScenesDeLaCite(SiteLu site, Func<LotDuSite, bool> habite, Cadrage cadrage = null)
        {
            this.site = site; this.cadrage = cadrage ?? new Cadrage(); Reste = new SolLibre(site); zones = site.Zones.Select(z => z.Contour.Select(P).ToArray()).ToArray(); var maisons = site.Lots.Where(habite).ToList(); foyers = maisons.Select(l => P(l.A + l.B) / 2 + P(l.VersLeFond) * l.Fond / 2).ToArray();
            Riverains(); Tournants(); var germes = Germes(maisons);
            // D'abord ce qui dit chaque quartier, à la plus belle place ; puis tout le reste, au plus près des maisons.
            for (int z = 0; z < zones.Length; z++) foreach (var (nom, _) in GOUTS[site.Zones[z].Classe].Take(PREMIERS)) Etablir(nom, germes.Where(g => g.zone == z).ToList());
            foreach (var g in germes.OrderBy(g => g.rang).ThenBy(g => g.hasard)) Essayer(g);
            Boisements(); var bati = new CiteDeMontagne.Voisinage(maisons); var toutes = new CiteDeMontagne.Voisinage(site.Lots); foreach (var l in site.Lots) if (!habite(l)) Enfricher(l, bati, toutes);
            Sentiers = new Sentiers(Reste, Scenes.Select(s => (s.Seuil, 1.6f)).Concat(maisons.Select(CiteDeMontagne.PorteDeLaCour).Where(p => p.HasValue).Select(p => (p.Value, 1.2f))).Concat(site.Communs.Where(c => c.Sorte != "halle" && c.Sorte != "clocher").Select(SolLibre.Abord)));
        }

        static float2 P(UnityEngine.Vector2 v) => new float2(v.x, v.y);
        static float2 P(UnityEngine.Vector3 v) => new float2(v.x, v.y);
        static uint Hacher(float2 p, uint sel) => math.max(1u, math.hash(new int3((int2)math.round(p * 10), (int)sel)));
        static float Part(uint h) => (h & 0xffffff) / 16777216f;

        int ZoneDe(float2 p) { for (int i = 0; i < zones.Length; i++) if (SolLibre.Dedans(zones[i], p)) return i; return -1; }
        bool DansLesMurs(int zone) => site.Zones[zone].Classe != "paysans";

        // ---------- Où commencer ----------

        List<Germe> Germes(List<LotDuSite> maisons)
        {
            var g = new List<Germe>();
            void Semer(float2 ou, float2 sens, int rang, (float2, float2)? mur = null)
            {
                if (!Reste.Libre(ou)) return; int z = ZoneDe(ou); if (z < 0) return;
                if (!DansLesMurs(z) && foyers.All(f => math.distance(f, ou) > PRES_DES_MAISONS)) return;
                g.Add(new Germe { ou = ou, sens = sens, zone = z, mur = mur, rang = rang, hasard = Hacher(ou, 100) });
            }
            // Le long du mur debout, du côté de la ville, passé son couloir.
            if (site.Enceintes.Count > 0) { var c = site.Enceintes[0].Contour; for (int i = 0; i + 1 < c.Length; i++) { float2 a = P(c[i]), b = P(c[i + 1]), d = math.normalize(b - a); for (float x = 3; x < math.distance(a, b) - 3; x += 3) Semer(a + d * x + new float2(-d.y, d.x) * (SolLibre.COULOIR + 0.6f), d, 1, (a, b)); } }
            // Derrière une cour, puis plus loin.
            foreach (var l in maisons) foreach (float loin in new[] { 0f, 2.5f, 6f }) Semer(P(l.A + l.B) / 2 + P(l.VersLeFond) * (l.Fond + 1.7f + loin), P(l.Vers), 0);
            // Le long d'une rue, des deux côtés.
            foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++)
                {
                    float2 a = P(r.Axe[i]), b = P(r.Axe[i + 1]); float long_ = math.distance(a, b); if (long_ < 3) continue; float2 d = (b - a) / long_;
                    for (float x = 1.5f; x < long_; x += 3) foreach (float cote in new[] { 1f, -1f }) Semer(a + d * x + new float2(-d.y, d.x) * (cote * (r.LargeurM / 2 + 1.8f)), d * cote, 0);
                }
            foreach (var t in site.Terrasses)
            {
                var c = t.Contour.Select(P).ToArray(); float2 m = c.Aggregate((u, v) => u + v) / c.Length;
                for (int i = 0; i < c.Length; i++) { float2 a = c[i], b = c[(i + 1) % c.Length], d = math.normalize(b - a), dedans = new float2(-d.y, d.x); if (math.dot(m - a, dedans) < 0) { dedans = -dedans; d = -d; } for (float x = 4; x < math.distance(a, b) - 4; x += 4) Semer(math.lerp(a, b, x / math.distance(a, b)) + dedans * 3.2f, d, 0); }
            }
            // Partout ailleurs, aligné sur la rue la plus proche.
            var axes = new List<(float2 a, float2 b)>(); foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) axes.Add((P(r.Axe[i]), P(r.Axe[i + 1])));
            var (bas, haut) = Reste.Bornes;
            for (float y = bas.y + 2; y < haut.y; y += 5) for (float x = bas.x + 2; x < haut.x; x += 5)
                {
                    var p = new float2(x, y); if (!Reste.Libre(p)) continue; float pres = float.MaxValue; float2 sens = new float2(1, 0);
                    foreach (var (a, b) in axes) { float2 e = b - a, q = a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e))); float d = math.distance(p, q); if (d < pres && math.lengthsq(e) > 1) { pres = d; sens = math.normalize(e); if (math.dot(p - q, new float2(-sens.y, sens.x)) < 0) sens = -sens; } }
                    Semer(p, sens, 2);
                }
            return g;
        }

        // Le plus grand rectangle libre dont le devant passe par ce germe, par pas d'une travée : à gauche, à droite, vers le fond.
        bool Grandir(in Germe g, out float x0, out float x1, out float z1)
        {
            x0 = -PAS; x1 = PAS; z1 = 2 * PAS; if (!Reste.Tout(g.ou, g.sens, x0, x1, 0, z1)) return false;
            for (bool encore = true; encore;)
            {
                encore = false;
                if (x1 - x0 < LARGE - 0.1f && Reste.Tout(g.ou, g.sens, x1, x1 + PAS, 0, z1)) { x1 += PAS; encore = true; }
                if (x1 - x0 < LARGE - 0.1f && Reste.Tout(g.ou, g.sens, x0 - PAS, x0, 0, z1)) { x0 -= PAS; encore = true; }
                if (z1 < LONG - 0.1f && Reste.Tout(g.ou, g.sens, x0, x1, z1, z1 + PAS)) { z1 += PAS; encore = true; }
            }
            return true;
        }

        float Penche(float2 o, float2 u, float w, float d)
        {
            float2 v = new float2(-u.y, u.x); float a = Reste.Hauteur(o), b = Reste.Hauteur(o + u * w), c = Reste.Hauteur(o + v * d), e = Reste.Hauteur(o + u * w + v * d);
            return math.max(math.max(math.abs(b - a), math.abs(e - c)) / w, math.max(math.abs(c - a), math.abs(e - b)) / d);
        }

        bool Convient(Genre k, in Germe g, float w, float d) => w >= k.min.x - 0.01f && d >= k.min.y - 0.01f && (!k.auMur || g.mur.HasValue);

        // Ouvre une scène de ce genre là où le germe a grandi ; faux si la terre y penche trop.
        bool Ouvrir(Genre k, in Germe g, float x0, float x1, float z1)
        {
            float w = math.min(x1 - x0, k.max.x), d = math.min(z1, k.max.y); w = math.floor(w / PAS + 0.01f) * PAS; d = math.floor(d / PAS + 0.01f) * PAS; float de = x0 + math.round((x1 - x0 - w) * Part(g.hasard ^ 0x5bd1e995) / PAS) * PAS; float2 coin = g.ou + g.sens * de;
            if (Penche(coin, g.sens, w, d) > k.pente) return false; int chez = ZoneDe(coin + g.sens * (w / 2) + new float2(-g.sens.y, g.sens.x) * (d / 2)); if (chez >= 0 && chez != g.zone) return false; // chacun chez soi
            // Contre un mur, la scène commence à son pied.
            float recul = k.auMur ? 0.55f : 0; coin -= new float2(-g.sens.y, g.sens.x) * recul; d += recul;
            var s = new Scene { sorte = k.nom, classe = site.Zones[g.zone].Classe, zone = g.zone, coin = coin, sens = g.sens, largeur = w, fond = d, passage = k.passage, labour = k.labour, graine = Hacher(coin, 101), mur = k.auMur ? g.mur : null, porte = w / 2 };
            k.meubler(new Atelier(s)); Scenes.Add(s); Reste.Cadre(coin, g.sens, -ALLEE, w + ALLEE, -ALLEE, d + ALLEE); Reste.Cadre(coin, g.sens, 0, w, 0, d, SolLibre.PLEIN); compte[(g.zone, k.nom)] = Compte(g.zone, k.nom) + 1; return true;
        }
        int Compte(int zone, string genre) => compte.TryGetValue((zone, genre), out int n) ? n : 0;

        // La scène qui dit un quartier s'ouvre à la plus grande place qu'il en a ; à défaut, il s'en passe.
        void Etablir(string nom, List<Germe> germes)
        {
            var k = GENRES[nom]; float mieux = 0; Germe choisi = default; float3 cadre = default;
            foreach (var g in germes)
            {
                if (!Grandir(g, out float x0, out float x1, out float z1) || !Convient(k, g, x1 - x0, z1)) continue; float w = math.min(x1 - x0, k.max.x), d = math.min(z1, k.max.y); if (Penche(g.ou + g.sens * x0, g.sens, w, d) > k.pente * 0.9f) continue;
                float vaut = w * d / (k.max.x * k.max.y) + 0.25f * Part(g.hasard) + (g.rang == 0 ? 0.3f : 0); if (vaut > mieux) { mieux = vaut; choisi = g; cadre = new float3(x0, x1, z1); }
            }
            if (mieux > 0) Ouvrir(k, choisi, cadre.x, cadre.y, cadre.z);
        }

        // Ce que ce bout de terre devient : le genre que son quartier préfère, parmi ceux qui y tiennent et qu'on n'a pas déjà à côté.
        void Essayer(in Germe g)
        {
            if (!Grandir(g, out float x0, out float x1, out float z1)) return;
            var essais = new List<(float vaut, Genre k)>(); uint h = g.hasard;
            foreach (var (nom, poids) in GOUTS[site.Zones[g.zone].Classe])
            {
                var k = GENRES[nom]; h = math.hash(new uint2(h, 7)); if (!Convient(k, g, x1 - x0, z1)) continue; int n = Compte(g.zone, nom); if (n >= k.fois) continue;
                float2 ici = g.ou; if (k.ecart > 0 && Scenes.Any(s => s.sorte == nom && math.distance(s.Milieu, ici) < k.ecart)) continue;
                float plein = math.min(x1 - x0, k.max.x) * math.min(z1, k.max.y) / (k.max.x * k.max.y); essais.Add((poids / (1 + 0.7f * n) * (0.3f + Part(h)) * (0.5f + 0.5f * plein), k));
            }
            foreach (var (_, k) in essais.OrderByDescending(e => e.vaut)) if (Ouvrir(k, g, x0, x1, z1)) return;
        }

        // ---------- Au bord de l'eau ----------

        // Entre le chemin et l'eau, du côté de la ville, la terre qu'on a aplanie : un débarcadère de part et d'autre du pont, et le lavoir
        // en aval. À combien de mètres du pont, dans le sens de l'eau ; on s'en éloigne tant que la place est prise.
        static readonly (string nom, float aval, float2 mesures)[] RIVERAINS = { ("débarcadère", 26, new float2(10.5f, 4.5f)), ("lavoir", 50, new float2(12, 4.5f)), ("débarcadère", -30, new float2(10.5f, 4.5f)) };
        const float A_L_ABRI = 1.9f, DEPUIS_L_EAU = 3.4f; // la hauteur de cette terre au-dessus de l'eau ; de combien elle s'écarte du bord

        void Riverains()
        {
            if (site.Ponts.Count == 0 || site.Eau.Length < 2) return; float2 pont = P(site.Ponts[0].Milieu), ville = site.Place.Select(P).Aggregate(default(float2), (s, p) => s + p) / math.max(1, site.Place.Length);
            // L'abscisse du pont le long de l'eau, et le sens où elle coule.
            var axe = site.Eau; var loin = new float[axe.Length]; for (int i = 1; i < axe.Length; i++) loin[i] = loin[i - 1] + math.distance(P(axe[i - 1]), P(axe[i])); float bas = axe[axe.Length - 1].z < axe[0].z ? 1 : -1, au = 0, d = 1e9f;
            for (int i = 0; i + 1 < axe.Length; i++) { float2 a = P(axe[i]), e = P(axe[i + 1]) - a; float t = math.saturate(math.dot(pont - a, e) / math.max(1e-6f, math.lengthsq(e))), k = math.distance(pont, a + e * t); if (k < d) { d = k; au = math.lerp(loin[i], loin[i + 1], t); } }
            foreach (var (nom, aval, mesures) in RIVERAINS)
                for (float plus = 0; plus < 60; plus += 2)
                {
                    float x = au + bas * (aval + math.sign(aval) * plus); int i = 0; while (i + 2 < axe.Length && loin[i + 1] < x) i++; float t = (x - loin[i]) / math.max(1e-3f, loin[i + 1] - loin[i]); if (t < 0 || t > 1) break;
                    float2 ici = math.lerp(P(axe[i]), P(axe[i + 1]), t), cours = math.normalizesafe(P(axe[i + 1]) - P(axe[i])), rive = new float2(-cours.y, cours.x); if (math.dot(rive, ville - ici) < 0) rive = -rive;
                    // Son devant est au chemin, son fond à l'eau.
                    float2 sens = new float2(-rive.y, rive.x), coin = ici + rive * (site.LargeurDeLEau / 2 + DEPUIS_L_EAU + mesures.y) - sens * (mesures.x / 2);
                    var s = new Scene { sorte = nom, coin = coin, sens = sens, largeur = mesures.x, fond = mesures.y, passage = 0.72f, graine = Hacher(coin, 101), porte = nom == "lavoir" ? PORTE_DU_LAVOIR : mesures.x / 2, niveau = math.lerp(axe[i].z, axe[i + 1].z, t) + A_L_ABRI }; bool pris = false;
                    for (float z = -0.5f; z <= s.fond && !pris; z += 1) for (float w = -0.5f; w <= s.largeur + 0.5f && !pris; w += 1) { float2 p = s.Ici(w, z); pris = Barre(p) || Scenes.Any(q => math.distance(q.Milieu, p) < q.largeur / 2 + 3); }
                    if (pris) continue; s.zone = Voisine(s.Milieu); s.classe = site.Zones[s.zone].Classe; Descendre(s); if (s.descente.HasValue) Reste.Cadre(coin, sens, s.porte - Descente.DEHORS - 0.5f, s.porte + Descente.DEHORS + 0.5f, math.dot(s.descente.Value.haut - coin, s.VersLeFond), 0, SolLibre.PLEIN);
                    GENRES[nom].meubler(new Atelier(s)); Scenes.Add(s); Reste.Cadre(coin, sens, -ALLEE, s.largeur + ALLEE, -ALLEE, s.fond + ALLEE); Reste.Cadre(coin, sens, 0, s.largeur, 0, s.fond, SolLibre.PLEIN); break;
                }
        }

        // Un moulin est au bord d'un chemin où deux roues et une bête ne tournent pas. En face, on a battu un rond de terre où les charrettes
        // font demi-tour, au plus près de sa porte.
        public const string TOURNANT = "tournant";
        static readonly float2 ROND = new float2(13, 8); const float DU_CHEMIN = 0.3f, A_PORTEE = 45;
        void Tournants()
        {
            foreach (var o in site.Communs)
            {
                if (o.Sorte != "moulin") continue; float2 moulin = P(o.Milieu); float mieux = A_PORTEE; Scene choisie = null;
                foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++)
                    {
                        float2 a = P(r.Axe[i]), b = P(r.Axe[i + 1]); float long_ = math.distance(a, b); if (long_ < 0.1f) continue; float2 d = (b - a) / long_;
                        for (float x = 0; x < long_; x += 1) foreach (float cote in new[] { 1f, -1f })
                            {
                                float2 sens = d * cote, bord = a + d * x + new float2(-sens.y, sens.x) * (r.LargeurM / 2); float loin = math.distance(bord, moulin); if (loin >= mieux || !Reste.Tout(bord, sens, -ROND.x / 2, ROND.x / 2, 1.4f, DU_CHEMIN + ROND.y)) continue;
                                float2 coin = bord - sens * (ROND.x / 2) + new float2(-sens.y, sens.x) * DU_CHEMIN; if (Penche(coin, sens, ROND.x, ROND.y) > 0.12f) continue;
                                var s = new Scene { sorte = TOURNANT, coin = coin, sens = sens, largeur = ROND.x, fond = ROND.y, passage = 0.8f, porte = ROND.x / 2, graine = Hacher(coin, 101) }; bool libre = true; for (float w = 0; w <= ROND.x && libre; w += 1) libre = HorsDesRues(s.Ici(w, 0)); if (libre) { mieux = loin; choisie = s; }
                            }
                    }
                if (choisie == null) continue; choisie.zone = Voisine(choisie.Milieu); choisie.classe = site.Zones[choisie.zone].Classe; Scenes.Add(choisie);
                Reste.Cadre(choisie.coin, choisie.sens, -ALLEE, ROND.x + ALLEE, -ALLEE, ROND.y + ALLEE); Reste.Cadre(choisie.coin, choisie.sens, 0, ROND.x, 0, ROND.y, SolLibre.PLEIN);
            }
        }
        bool HorsDesRues(float2 p)
        {
            foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) { float2 a = P(r.Axe[i]), e = P(r.Axe[i + 1]) - a; if (math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e)))) < r.LargeurM / 2 + DU_CHEMIN - 0.05f) return false; } return true;
        }

        // Du chemin qui surplombe une scène à sa porte. L'escalier part du bord du chemin ; la terre où il mène se règle au milieu d'une de
        // ses marches : aucune n'affleure.
        const float JUSQU_AU_CHEMIN = 9, AU_BORD = 0.4f;
        void Descendre(Scene s)
        {
            for (float d = 0; d < JUSQU_AU_CHEMIN; d += 0.05f)
            {
                float2 p = s.Ici(s.porte, -d);
                foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++)
                    {
                        float2 a = P(r.Axe[i]), e = P(r.Axe[i + 1]) - a; float t = math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e))); if (math.distance(p, a + e * t) > r.LargeurM / 2 + AU_BORD) continue;
                        float niveau = math.lerp(r.Axe[i].z, r.Axe[i + 1].z, t) + 0.03f, tombe = niveau - s.niveau.Value; if (tombe < 3 * Descente.MARCHE) return;
                        s.niveau = niveau - (math.floor(tombe / Descente.MARCHE) + 0.5f) * Descente.MARCHE; s.descente = new Descente { haut = p, vers = s.VersLeFond, niveau = niveau, bas = s.niveau.Value }; return;
                    }
            }
        }

        // Le quartier d'un point, ou le plus proche s'il n'est dans aucun.
        int Voisine(float2 p)
        {
            int z = ZoneDe(p); if (z >= 0) return z; float d = 1e9f;
            for (int i = 0; i < zones.Length; i++) for (int k = 0, j = zones[i].Length - 1; k < zones[i].Length; j = k++) { float2 a = zones[i][j], e = zones[i][k] - a; float loin = math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e)))); if (loin < d) { d = loin; z = i; } }
            return z;
        }

        // ---------- Ce que chaque quartier aime ----------

        const int PREMIERS = 2; // les premiers de chaque liste disent le quartier : chacun l'a au moins une fois, s'il en a la place
        static readonly Dictionary<string, (string nom, float poids)[]> GOUTS = new Dictionary<string, (string, float)[]>(StringComparer.Ordinal)
        {
            ["nobles"] = new[] { ("jardin noble", 4f), ("verger", 2.5f), ("pré", 1.6f), ("simples", 1.2f), ("vigne", 1.5f), ("ombrage", 1.5f) },
            ["marchands"] = new[] { ("entrepôt", 2.4f), ("potager", 2.2f), ("verger", 2.2f), ("ombrage", 2f), ("jardin noble", 0.7f), ("lessive", 1f), ("étendage", 0.6f) },
            ["clercs"] = new[] { ("cimetière", 2f), ("simples", 3f), ("verger", 2.6f), ("potager", 2.2f), ("vigne", 1.8f), ("ombrage", 1.4f), ("ruchers", 1.2f) },
            ["artisans"] = new[] { ("étendage", 3f), ("chantier de bois", 2.2f), ("charron", 2.2f), ("potager", 2.4f), ("basse-cour", 1.4f), ("lessive", 1.6f), ("ombrage", 1f), ("verger", 1f), ("cabanes", 0.7f) },
            ["tanneurs"] = new[] { ("tannage", 4f), ("basse-cour", 1.8f), ("potager", 2f), ("chantier de bois", 1f), ("cabanes", 1.6f), ("terrain vague", 1.2f), ("lessive", 0.8f) },
            ["petites gens"] = new[] { ("cabanes", 4f), ("basse-cour", 3f), ("potager", 3.4f), ("lessive", 2f), ("terrain vague", 1.8f), ("ombrage", 1f), ("verger", 0.8f) },
            ["paysans"] = new[] { ("pré", 2.6f), ("verger", 2.8f), ("potager", 2.8f), ("basse-cour", 2.2f), ("aire à foin", 2f), ("vigne", 1.8f), ("ruchers", 0.8f), ("ombrage", 0.5f) },
        };

        static readonly Dictionary<string, Genre> GENRES = new[]
        {
            new Genre { nom = "potager", min = new float2(6, 6), max = new float2(15, 13.5f), pente = 0.2f, labour = 0.8f, fois = 9, meubler = Potager },
            new Genre { nom = "verger", min = new float2(10.5f, 9), max = new float2(25.5f, 21), pente = 0.4f, fois = 5, ecart = 26, meubler = Verger },
            new Genre { nom = "pré", min = new float2(13.5f, 12), max = new float2(30, 24), pente = 0.34f, fois = 4, ecart = 30, meubler = Pre },
            new Genre { nom = "basse-cour", min = new float2(7.5f, 6), max = new float2(12, 10.5f), pente = 0.18f, passage = 0.72f, fois = 5, ecart = 18, meubler = BasseCour },
            new Genre { nom = "aire à foin", min = new float2(9, 9), max = new float2(18, 13.5f), pente = 0.2f, passage = 0.42f, fois = 3, ecart = 30, meubler = AireAFoin },
            new Genre { nom = "vigne", min = new float2(9, 7.5f), max = new float2(19.5f, 13.5f), pente = 0.5f, labour = 0.55f, fois = 4, ecart = 24, meubler = Vigne },
            new Genre { nom = "ruchers", min = new float2(6, 6), max = new float2(9, 7.5f), pente = 0.3f, fois = 2, ecart = 40, meubler = Ruchers },
            new Genre { nom = "ombrage", min = new float2(6, 6), max = new float2(9, 9), pente = 0.22f, passage = 0.5f, fois = 4, ecart = 30, meubler = Ombrage },
            new Genre { nom = "étendage", min = new float2(9, 7.5f), max = new float2(16.5f, 13.5f), pente = 0.16f, passage = 0.42f, fois = 5, ecart = 16, meubler = Etendage },
            new Genre { nom = "tannage", min = new float2(7.5f, 6), max = new float2(13.5f, 12), pente = 0.14f, passage = 0.8f, fois = 6, ecart = 13, meubler = Tannage },
            new Genre { nom = "chantier de bois", min = new float2(7.5f, 6), max = new float2(13.5f, 10.5f), pente = 0.16f, passage = 0.66f, fois = 4, ecart = 24, meubler = ChantierDeBois },
            new Genre { nom = "charron", min = new float2(7.5f, 6), max = new float2(12, 9), pente = 0.16f, passage = 0.72f, fois = 4, ecart = 24, meubler = Charron },
            new Genre { nom = "entrepôt", min = new float2(7.5f, 7.5f), max = new float2(15, 12), pente = 0.14f, passage = 0.78f, fois = 4, ecart = 22, meubler = Entrepot },
            new Genre { nom = "lessive", min = new float2(6, 6), max = new float2(10.5f, 9), pente = 0.2f, passage = 0.3f, fois = 4, ecart = 20, meubler = Lessive },
            new Genre { nom = "cabanes", min = new float2(7.5f, 6), max = new float2(24, 7.5f), pente = 0.18f, passage = 0.74f, fois = 7, ecart = 0, auMur = true, meubler = Cabanes },
            new Genre { nom = "terrain vague", min = new float2(6, 4.5f), max = new float2(12, 9), pente = 0.34f, passage = 0.45f, fois = 4, ecart = 22, meubler = TerrainVague },
            new Genre { nom = "cimetière", min = new float2(10.5f, 9), max = new float2(22.5f, 16.5f), pente = 0.24f, fois = 1, meubler = Cimetiere },
            new Genre { nom = "simples", min = new float2(7.5f, 7.5f), max = new float2(13.5f, 13.5f), pente = 0.16f, passage = 0.36f, fois = 3, ecart = 30, meubler = Simples },
            new Genre { nom = "jardin noble", min = new float2(12, 10.5f), max = new float2(22.5f, 21), pente = 0.14f, passage = 0.22f, fois = 3, ecart = 26, meubler = JardinNoble },
            new Genre { nom = "débarcadère", meubler = Debarcadere }, new Genre { nom = "lavoir", meubler = Lavoir }, // au bord de l'eau seulement
        }.ToDictionary(k => k.nom);
        public static IEnumerable<string> PremiersDe(string classe) => GOUTS[classe].Take(PREMIERS).Select(g => g.nom);
        public static IEnumerable<string> Classes => GOUTS.Keys;

        // ---------- Le décorateur ----------

        // Il pose dans le repère d'une scène, x le long de son devant, z vers son fond, et se souvient de ce qu'il a mis. Un `tour` nul
        // tourne une pièce vers le devant ; 180, vers le fond ; 90, vers la gauche ; -90, vers la droite.
        sealed class Atelier
        {
            public readonly Scene s; public Random r; readonly List<float3> pris = new List<float3>(); readonly float cap;
            public Atelier(Scene s) { this.s = s; r = new Random(s.graine); cap = math.degrees(math.atan2(-s.sens.y, s.sens.x)); }
            public float W => s.largeur; public float D => s.fond; public string Classe => s.classe;
            public bool Riche => s.classe == "nobles" || s.classe == "marchands" || s.classe == "clercs";
            public bool Chance(float p) => r.NextFloat() < p;

            public bool Libre(float x, float z, float rayon) { foreach (var p in pris) if (math.distance(p.xy, new float2(x, z)) < p.z + rayon) return false; return true; }
            public void Garder(float x, float z, float rayon) => pris.Add(new float3(x, z, rayon));
            // `jeu` : de combien elle peut tourner, d'un côté ou de l'autre.
            public void Mettre(string piece, float x, float z, float tour, float rayon, float jeu = 0) { s.choses.Add(new Chose { piece = piece, ou = s.Ici(x, z), cap = cap + tour + (jeu > 0 ? r.NextFloat(-jeu, jeu) : 0), rayon = rayon }); Garder(x, z, rayon); }
            // Au hasard, dans ce rectangle, là où il reste de la place ; faux s'il n'y en a pas.
            public bool Semer(string piece, float rayon, float x0, float x1, float z0, float z1, float tour = 0, float jeu = 180)
            {
                for (int k = 0; k < 14; k++) { if (x1 - x0 < 2 * rayon || z1 - z0 < 2 * rayon) return false; float x = r.NextFloat(x0 + rayon, x1 - rayon), z = r.NextFloat(z0 + rayon, z1 - rayon); if (!Libre(x, z, rayon)) continue; Mettre(piece, x, z, tour, rayon, jeu); return true; }
                return false;
            }
            public bool Semer(string piece, float rayon, float bord = 0.7f) => Semer(piece, rayon, bord, W - bord, bord, D - bord);

            // Un module, son milieu en (x, z). Un muret et une clôture du kit partent de leur bout gauche.
            public void Module(string piece, float x, float z, float tour)
            {
                math.sincos(math.radians(cap + tour), out float si, out float co); float2 ou = s.Ici(x, z); if (piece.StartsWith("mur", StringComparison.Ordinal) || piece.StartsWith("cloture_", StringComparison.Ordinal)) ou -= new float2(co, -si) * (PAS / 2);
                s.choses.Add(new Chose { piece = piece, ou = ou, cap = cap + tour, rayon = 0.4f, module = true });
            }
            // Des modules bout à bout, de x0 à x1 ; ceux qui toucheraient autre chose manquent.
            public void Rang(Func<int, string> piece, float x0, float x1, float z, float tour = 0, float manque = 0)
            {
                int n = (int)math.floor((x1 - x0) / PAS + 0.05f); float debut = (x0 + x1 - n * PAS) / 2;
                for (int k = 0; k < n; k++) { float x = debut + (k + 0.5f) * PAS; if (r.NextFloat() < manque || !Libre(x, z, 0.6f)) continue; Module(piece(k), x, z, tour); Garder(x, z, 0.62f); }
            }
            public void Rang(string piece, float x0, float x1, float z, float tour = 0, float manque = 0) => Rang(_ => piece, x0, x1, z, tour, manque);
            // La même chose, du devant vers le fond.
            public void Colonne(string piece, float x, float z0, float z1, float tour = 90) => Colonne(_ => piece, x, z0, z1, tour);
            public void Colonne(Func<int, string> piece, float x, float z0, float z1, float tour = 90)
            {
                int n = (int)math.floor((z1 - z0) / PAS + 0.05f); float debut = (z0 + z1 - n * PAS) / 2; for (int k = 0; k < n; k++) { float z = debut + (k + 0.5f) * PAS; if (!Libre(x, z, 0.6f)) continue; Module(piece(k), x, z, tour); Garder(x, z, 0.62f); }
            }

            // Une clôture tout autour ; `porte` travées s'ouvrent au milieu du devant, ou à partir de la travée `ou`. Rend le milieu de
            // cette porte. `sorte` finit par « _ » quand ses modules ont deux dessins.
            public float Clore(string sorte, int porte, int ou = -1)
            {
                int nx = (int)math.round(W / PAS), nz = (int)math.round(D / PAS), g0 = ou >= 0 ? ou : (nx - porte) / 2; string Piece(int k) => sorte.EndsWith("_", StringComparison.Ordinal) ? sorte + ((k + (int)(s.graine & 1)) & 1) : sorte;
                for (int k = 0; k < nx; k++) { float x = (k + 0.5f) * W / nx; if (k < g0 || k >= g0 + porte) Module(Piece(k), x, 0, 0); Module(Piece(k + 1), x, D, 180); }
                for (int k = 0; k < nz; k++) { float z = (k + 0.5f) * D / nz; if (!s.closAGauche) Module(Piece(k), 0, z, 90); if (!s.closADroite) Module(Piece(k + 1), W, z, -90); } s.close = true;
                return s.porte = (g0 + porte / 2f) * W / nx;
            }
            // De quoi chacun se clôt : la haie taillée et la pierre chez le riche, les pieux chez l'artisan, l'osier et les perches ailleurs.
            public string Haie()
            {
                float t = r.NextFloat();
                switch (s.classe)
                {
                    case "nobles": return t < 0.6f ? "haie_taillee" : "muret_";
                    case "marchands": return t < 0.45f ? "haie_taillee" : t < 0.75f ? "cloture_pieux_" : "muret_";
                    case "clercs": return t < 0.45f ? "haie_haute" : t < 0.8f ? "muret_" : "cloture_osier_";
                    case "paysans": return t < 0.34f ? "cloture_osier_" : t < 0.62f ? "cloture_perches_" : t < 0.85f ? "muret_" : "claie";
                    case "petites gens": return t < 0.55f ? "cloture_osier_" : t < 0.85f ? "cloture_perches_" : "claie";
                    default: return t < 0.45f ? "cloture_pieux_" : t < 0.8f ? "cloture_osier_" : "claie";
                }
            }
            // Ce que cette clôture prend au-dedans.
            public static float Epaisseur(string haie) => haie == "haie_haute" ? 1.0f : haie == "haie_taillee" ? 0.8f : 0.55f;
            public void Planter(string espece, float x, float z, float taille) { s.arbres.Add(new Pied { espece = espece, ou = s.Ici(x, z), taille = taille }); Garder(x, z, 0.55f); }
            // Une ruche regarde le midi, où que la scène soit tournée.
            public void Ruches(float x, float z) { s.choses.Add(new Chose { piece = "ruches", ou = s.Ici(x, z), cap = 0, rayon = 1.05f }); Garder(x, z, 1.1f); }
            public void Volaille(int combien, float x0, float x1, float z0, float z1) { for (int k = 0; k < combien; k++) Semer(k == 1 ? "coq" : "poule_" + r.NextInt(2), 0.3f, x0, x1, z0, z1); }
        }

        // ---------- Les scènes ----------

        // Ce qu'on sème dans une planche ; le riche y met plus de fleurs.
        public static string Legume(ref Random r, bool riche) { float t = r.NextFloat(); return t < 0.27f ? "planche_chou" : t < 0.5f ? "planche_poireau" : t < 0.66f ? "planche_feve" : t < 0.8f ? "planche_herbes" : t < (riche ? 0.9f : 0.84f) ? "planche_fleurs" : "planche_nue"; }
        static string Legume(Atelier a) => Legume(ref a.r, a.Riche);

        // Des planches bêchées de part et d'autre d'une allée, un rang par légume.
        static void Potager(Atelier a)
        {
            string haie = a.Haie(); float porte = a.Clore(haie, 1), bord = Atelier.Epaisseur(haie);
            for (float z = 0.6f; z < a.D - 0.5f; z += 1.1f) a.Garder(porte, z, 0.05f); // l'allée reste libre
            a.Mettre("tonneau_d_eau", porte + 1.05f, bord + 0.45f, 0, 0.42f, 90); if (a.W > 8 && a.D > 7) a.Planter("fruitier", a.Chance(0.5f) ? bord + 1.1f : a.W - bord - 1.1f, a.D - bord - 1.1f, a.r.NextFloat(0.6f, 0.85f));
            if (a.Chance(0.55f)) a.Semer("epouvantail", 0.35f, bord, a.W - bord, a.D * 0.35f, a.D - bord, 0, 40); if (a.Chance(0.35f)) a.Semer("tas_de_pierres", 0.75f, bord, a.W - bord, bord, a.D - bord); if (a.Chance(0.3f)) a.Semer("brouette", 0.8f, bord, a.W - bord, bord, a.D * 0.5f);
            for (float z = bord + 1.2f; z <= a.D - bord - 0.55f; z += 1.9f) { string g = Legume(a), d = a.Chance(0.35f) ? g : Legume(a); a.Rang(g, bord, porte - 0.5f, z, 0, 0.04f); a.Rang(d, porte + 0.5f, a.W - bord, z, 0, 0.04f); }
        }

        // Des fruitiers en quinconce sur l'herbe, et ce qui la broute.
        static void Verger(Atelier a)
        {
            a.Clore(a.Classe == "paysans" ? "cloture_perches_" : a.Riche ? "haie_haute" : a.Haie(), a.Classe == "paysans" ? 2 : 1); int rang = 0;
            for (float z = 2.7f; z <= a.D - 2.2f; z += 4.9f, rang++) for (float x = 2.6f + (rang & 1) * 2.4f; x <= a.W - 2.2f; x += 4.9f) if (a.Chance(0.93f)) a.Planter("fruitier", x + a.r.NextFloat(-0.45f, 0.45f), z + a.r.NextFloat(-0.45f, 0.45f), a.r.NextFloat(0.72f, 1.08f));
            if (a.Chance(a.Classe == "clercs" ? 0.8f : 0.35f)) a.Ruches(a.W * a.r.NextFloat(0.3f, 0.7f), a.D - 1.5f);
            float t = a.r.NextFloat(); int n = (int)(a.W * a.D / 65); if (a.Classe == "nobles") n = 0;
            for (int k = 0; k < n; k++) if (t < 0.5f) a.Semer("mouton_" + a.r.NextInt(3), 0.75f, 1.2f); else if (t < 0.75f) a.Semer("oie_" + a.r.NextInt(2), 0.45f, 1.2f); else a.Semer(k == 0 ? "porc_1" : "porc_0", 0.8f, 1.2f);
            if (a.Chance(0.5f)) a.Semer("panier_0", 0.35f, 1.2f); if (a.Chance(0.3f)) a.Semer("foin", 1.0f, 1.2f);
        }

        // De l'herbe, une clôture de perches, des bêtes et leur mangeoire.
        static void Pre(Atelier a)
        {
            bool haras = a.Classe == "nobles"; float porte = a.Clore(haras ? "muret_" : "cloture_perches_", 2); for (float z = 0.6f; z < 3; z += 0.8f) a.Garder(porte, z, 0.7f);
            a.Semer("mangeoire", 1.1f, 1, a.W - 1, a.D * 0.5f, a.D - 0.6f, 0, 14); a.Semer("auge", 0.85f, 1, a.W - 1, 1, a.D * 0.5f, 0, 30); a.Planter(a.Chance(0.6f) ? "fruitier" : "frene", a.r.NextFloat(2.2f, 4), a.D - a.r.NextFloat(2.2f, 4), a.r.NextFloat(0.6f, 0.95f)); if (a.W > 20) a.Planter("frene", a.W - 3, 3.2f, a.r.NextFloat(0.55f, 0.8f));
            float t = a.r.NextFloat(); int n = 3 + (int)(a.W * a.D / 150);
            for (int k = 0; k < n; k++) if (haras) a.Semer("cheval_0", 1.4f, 1); else if (t < 0.55f) a.Semer("vache_" + a.r.NextInt(3), 1.4f, 1); else { a.Semer("mouton_" + a.r.NextInt(3), 0.75f, 1); a.Semer("mouton_" + a.r.NextInt(3), 0.75f, 1); }
            if (!haras && t > 0.8f) a.Semer("chevre_0", 0.7f, 1); if (a.Chance(0.4f)) a.Semer("foin", 1.0f, 1);
        }

        // La soue, le poulailler, le fumier, et tout ce qui fouille entre eux.
        static void BasseCour(Atelier a)
        {
            a.Clore(a.Chance(0.5f) ? "claie" : "cloture_pieux_", 1); bool gauche = a.Chance(0.5f); float x = gauche ? 1.75f : a.W - 1.75f, autre = a.W - x; a.Mettre("soue", x, a.D - 1.45f, 0, 1.45f, 4); a.Mettre("poulailler", autre + (gauche ? 0.45f : -0.45f), a.D - 1.2f, 0, 1.0f, 8);
            a.Garder(autre + (gauche ? 0.45f : -0.45f), a.D - 2.3f, 0.5f); a.Mettre("fumier", gauche ? a.W - 1.6f : 1.6f, 1.5f, 0, 1.15f, 20); a.Semer("auge", 0.8f, 0.6f, a.W - 0.6f, a.D * 0.3f, a.D * 0.7f, 0, 25);
            for (int k = a.r.NextInt(1, 3); k > 0; k--) a.Semer("porc_" + (k & 1), 0.8f); for (int k = a.r.NextInt(0, 4); k > 0; k--) a.Semer("porcelet", 0.38f); a.Volaille(a.r.NextInt(3, 7), 0.6f, a.W - 0.6f, 0.6f, a.D - 1.4f); if (a.Chance(0.45f)) a.Semer("oie_" + a.r.NextInt(2), 0.45f);
            if (a.Chance(0.4f)) a.Semer("sac_0", 0.32f, 0.6f); if (a.Chance(0.5f)) a.Semer("seau", 0.25f, 0.6f);
        }

        // Le foin du faubourg : ses meules, la charrette qui l'apporte, la paire de bœufs dételée.
        static void AireAFoin(Atelier a)
        {
            a.Mettre("meule", 2.5f, a.D - 2.5f, 0, 1.9f, 180); if (a.W > 12) a.Mettre("meule", a.W - 2.6f, a.D - a.r.NextFloat(2.5f, 3.4f), 0, 1.9f, 180); a.Semer("charrette_de_foin", 1.9f, 0.5f, a.W - 0.5f, 0.5f, a.D * 0.75f, 0, 60); if (a.Chance(0.75f)) a.Semer("boeufs", 1.6f, 0.4f);
            for (int k = a.r.NextInt(1, 4); k > 0; k--) a.Semer("foin", 1.0f, 0.4f); if (a.Chance(0.6f)) a.Semer("chien_" + a.r.NextInt(2), 0.5f, 0.4f); a.Volaille(a.r.NextInt(0, 5), 0.4f, a.W - 0.4f, 0.4f, a.D - 0.4f);
        }

        // Des rangs d'échalas en travers de la pente.
        static void Vigne(Atelier a)
        {
            bool clos = a.Classe != "paysans"; if (clos) a.Clore("muret_", 1); if (a.Chance(0.7f)) a.Semer("tas_de_pierres", 0.75f, 0.7f); if (a.Chance(0.5f)) a.Planter("fruitier", a.W - 1.6f, a.D - 1.6f, a.r.NextFloat(0.6f, 0.85f)); if (a.Chance(0.4f)) a.Semer("panier_0", 0.35f, 0.7f);
            for (float z = 1.35f; z <= a.D - 0.8f; z += 1.65f) a.Rang("vigne", 0.6f, a.W - 0.6f, z, 0, 0.05f);
        }

        static void Ruchers(Atelier a)
        {
            a.Clore("cloture_osier_", 1); a.Ruches(a.W * 0.3f, a.D * 0.62f); if (a.W > 7) a.Ruches(a.W * 0.72f, a.D * 0.68f); a.Planter("fruitier", a.W * 0.5f, a.D - 1.1f, a.r.NextFloat(0.6f, 0.9f)); a.Rang("planche_fleurs", 0.8f, a.W * 0.5f - 0.6f, 1.4f); a.Rang("planche_herbes", a.W * 0.5f + 0.6f, a.W - 0.8f, 1.4f);
        }

        // Un grand arbre et ce qu'on met dessous pour s'asseoir : là où un quartier se retrouve.
        static void Ombrage(Atelier a)
        {
            float2 m = new float2(a.W / 2, a.D / 2 + 0.3f); a.Planter(a.Classe == "petites gens" ? "frene" : "tilleul", m.x, m.y, a.r.NextFloat(0.62f, 0.86f)); string banc = a.Riche ? "banc_de_pierre" : "banc"; float tour = a.r.NextFloat(-20, 20);
            for (int k = 0; k < 4; k++) { if (a.Chance(0.2f)) continue; float t = math.radians(90 * k + tour); a.Mettre(banc, m.x + math.sin(t) * 1.75f, m.y - math.cos(t) * 1.75f, -90 * k - tour, 0.75f); }
            if (a.Chance(0.5f)) a.Semer("tonneau", 0.4f, 0.3f); if (a.Chance(0.5f)) a.Semer("chien_0", 0.5f, 0.3f); if (a.Chance(0.6f)) a.Semer("pigeons", 0.6f, 0.3f); if (a.Classe == "clercs") a.Semer("buis_boule", 0.5f, 0.3f);
        }

        // Les rames où sèche le drap tendu, et devant elles les cuves de teinture.
        static void Etendage(Atelier a)
        {
            int n = math.clamp((int)(a.W / 3.2f), 2, 4); for (int k = 0; k < n; k++) a.Mettre("cuve_de_teinture_" + (k + (int)(a.s.graine % 3)) % 3, 1.5f + k * (a.W - 3) / (n - 1) * 0.72f, 1.3f, 0, 0.85f, 180); a.Mettre("tonneau_d_eau", a.W - 0.9f, 1.0f, 0, 0.42f, 90); a.Semer("panier_1", 0.35f, 0.4f, a.W - 0.4f, 0.4f, 3); a.Semer("seau", 0.25f, 0.4f, a.W - 0.4f, 0.4f, 3);
            int cols = (int)math.floor((a.W - 0.6f) / 3.7f); float pas = (a.W - 0.6f) / cols; for (float z = 3.7f; z <= a.D - 0.7f; z += 2.3f) for (int c = 0; c < cols; c++) { if (a.Chance(0.13f)) continue; float x = 0.3f + (c + 0.5f) * pas; a.Mettre("rame_a_drap_" + a.r.NextInt(3), x, z, a.Chance(0.5f) ? 0 : 180, 1.1f, 2); }
            if (a.Chance(0.5f)) a.Semer("ballots", 0.85f, 0.3f); if (a.Chance(0.4f)) a.Semer("brouette", 0.8f, 0.3f);
        }

        // Les cuves enterrées où trempent les peaux, les cadres où elles sèchent.
        static void Tannage(Atelier a)
        {
            float x1 = a.W - 1.3f; int cols = math.max(2, (int)math.floor((a.W - 0.8f) / 2.5f)); for (float z = 3.1f; z <= a.D - 1.2f; z += 2.45f) for (int c = 0; c < cols; c++) if (a.Chance(0.88f)) a.Mettre("cuve_de_tan", 1.3f + c * (x1 - 1.3f) / (cols - 1), z, 0, 1.05f, 180);
            int n = (int)(a.W / 2); for (int k = 0; k < n; k++) if (a.Chance(0.8f)) a.Mettre("peau_tendue_" + a.r.NextInt(2), 1 + k * (a.W - 2) / math.max(1, n - 1), 0.9f, 180, 0.72f, 8);
            a.Semer("chevalet_a_peaux", 0.8f, 0.3f); a.Semer("tonneau", 0.4f, 0.3f); a.Semer("seau", 0.25f, 0.3f); a.Semer("seau", 0.25f, 0.3f); if (a.Chance(0.5f)) a.Semer("tas_d_ordures", 0.8f, 0.3f); if (a.Chance(0.5f)) a.Semer("corbeaux", 0.7f, 0.3f);
        }

        static void ChantierDeBois(Atelier a)
        {
            a.Mettre("pile_de_troncs", 2.1f, a.D - 1.4f, 0, 1.5f, 6); a.Mettre("pile_de_planches", a.W - 1.8f, a.D - 1.2f, 0, 1.2f, 6); a.Semer("chevre", 1.1f, 0.3f, a.W - 0.3f, 1, a.D - 2, 0, 30); a.Semer("pile_de_planches", 1.25f, 0.3f, a.W - 0.3f, 0.3f, a.D - 0.3f, 90, 10); if (a.Chance(0.6f)) a.Semer("pile_de_troncs", 1.6f, 0.3f, a.W - 0.3f, 0.3f, a.D - 0.3f, 90, 8);
            a.Semer("billot", 0.95f, 0.3f); a.Semer("buches_0", 0.95f, 0.3f); if (a.Chance(0.6f)) a.Semer("charrette", 1.75f, 0.3f); if (a.Chance(0.5f)) a.Semer("brouette", 0.8f, 0.3f);
        }

        static void Charron(Atelier a)
        {
            a.Semer(a.Chance(0.5f) ? "charrette_cassee" : "charrette", 1.75f, 0.3f, a.W - 0.3f, a.D * 0.3f, a.D - 0.3f); a.Semer("tas_de_charbon", 0.95f, 0.3f, a.W - 0.3f, a.D * 0.5f, a.D - 0.3f); a.Semer("meule_a_aiguiser", 0.5f, 0.3f); a.Semer("tonneaux_en_pile", 1.15f, 0.3f); a.Semer("pile_de_planches", 1.25f, 0.3f);
            a.Semer("enclume", 0.45f, 0.3f); a.Semer("tonneau_d_eau", 0.42f, 0.3f); a.Semer("caisse_0", 0.45f, 0.3f); if (a.Chance(0.4f)) a.Semer("chien_0", 0.5f, 0.3f);
        }

        // Ce que le marchand attend ou fait partir.
        static void Entrepot(Atelier a)
        {
            a.Semer("chariot_bache", 2.0f, 0.2f, a.W - 0.2f, 0.2f, a.D - 0.2f, 0, 25); if (a.W * a.D > 90) a.Semer("charrette_de_tonneaux", 2.0f, 0.2f, a.W - 0.2f, 0.2f, a.D - 0.2f, 90, 25);
            foreach (string piece in new[] { "tonneaux_en_pile", "ballots", "sacs_en_tas", "ballots" }) a.Semer(piece, piece == "tonneaux_en_pile" ? 1.15f : 0.88f, 0.4f, a.W - 0.4f, a.D * 0.35f, a.D - 0.4f, 0, 12); foreach (string piece in new[] { "coffre", "caisse_0", "caisse_1", "casier_0", "tonneau", "tonneau" }) if (a.Chance(0.75f)) a.Semer(piece, piece.StartsWith("casier", StringComparison.Ordinal) ? 0.6f : 0.46f, 0.4f);
            if (a.Chance(0.7f)) a.Semer("mulet_bate", 1.25f, 0.3f); if (a.Chance(0.4f)) a.Semer("chien_1", 0.5f, 0.3f);
        }

        static void Lessive(Atelier a)
        {
            for (float z = 1.9f; z <= a.D - 1; z += 2.4f) a.Mettre("linge", a.W / 2 + a.r.NextFloat(-0.3f, 0.3f) + (a.W > 8 ? a.r.NextFloat(-1, 1) : 0), z, a.Chance(0.5f) ? 0 : 180, 1.15f, 6);
            a.Semer("cuvier", 0.65f, 0.2f); a.Semer("tonneau_d_eau", 0.42f, 0.2f); a.Semer("panier_1", 0.35f, 0.2f); a.Semer("seau", 0.25f, 0.2f); if (a.Chance(0.5f)) a.Semer("chat", 0.3f, 0.2f); a.Volaille(a.r.NextInt(0, 4), 0.2f, a.W - 0.2f, 0.2f, a.D - 0.2f);
        }

        // Des cabanes de planches contre le mur de la ville, un feu pour plusieurs, les bêtes au milieu.
        static void Cabanes(Atelier a)
        {
            for (float x = 1.9f; x <= a.W - 1.7f; x += 3.45f)
            {
                float t = a.r.NextFloat(); if (t < 0.68f) { a.Mettre("cabane_" + a.r.NextInt(2), x, 0.05f, 180, 0.4f); a.Garder(x, 1.2f, 1.6f); }
                else if (t < 0.8f) { a.Mettre("abri", x, 0.05f, 180, 0.4f); a.Garder(x, 0.9f, 1.3f); } else if (t < 0.92f) a.Mettre("tas_d_ordures", x, 1.1f, 0, 0.85f, 180); else { a.Mettre("buches_0", x, 0.05f, 180, 0.4f); a.Garder(x, 0.4f, 0.9f); }
            }
            for (float x = a.r.NextFloat(2.5f, 5); x < a.W - 1.5f; x += a.r.NextFloat(7, 10)) if (a.Libre(x, a.D - 2.2f, 0.7f)) { a.Mettre("feu_de_camp", x, a.D - 2.2f, 0, 0.65f, 180); if (a.Chance(0.7f)) a.Mettre("banc", x, a.D - 0.8f, 0, 0.6f, 10); }
            for (int k = (int)(a.W / 5); k > 0; k--) { float t = a.r.NextFloat(); if (t < 0.3f) a.Semer("linge", 1.2f, 0.2f, a.W - 0.2f, 3, a.D, 0, 8); else a.Semer(t < 0.42f ? "tonneau_d_eau" : t < 0.54f ? "seau" : t < 0.66f ? "panier_1" : t < 0.8f ? "pots" : t < 0.9f ? "cuvier" : "billot", t > 0.9f ? 0.95f : 0.5f, 0.2f, a.W - 0.2f, 2.9f, a.D); }
            a.Volaille(a.r.NextInt(1, 5), 0.2f, a.W - 0.2f, 2.9f, a.D); if (a.Chance(0.6f)) a.Semer("chien_" + a.r.NextInt(2), 0.5f, 0.2f, a.W - 0.2f, 2.9f, a.D); if (a.Chance(0.4f)) a.Semer("porc_0", 0.8f, 0.2f, a.W - 0.2f, 2.9f, a.D); if (a.Chance(0.35f)) a.Semer("chevre_0", 0.7f, 0.2f, a.W - 0.2f, 2.9f, a.D);
        }

        static void TerrainVague(Atelier a)
        {
            a.Semer("tas_d_ordures", 0.85f, 0.2f); if (a.Chance(0.6f)) a.Semer("tas_d_ordures", 0.85f, 0.2f); a.Semer(a.Chance(0.5f) ? "charrette_cassee" : "tas_de_pierres", 1.7f, 0.2f); for (int k = a.r.NextInt(1, 4); k > 0; k--) a.Semer("porc_0", 0.8f, 0.2f); if (a.Chance(0.7f)) a.Semer("corbeaux", 0.7f, 0.2f); if (a.Chance(0.5f)) a.Semer("chien_1", 0.5f, 0.2f); if (a.Chance(0.4f)) a.Semer("buches_1", 0.7f, 0.2f);
            for (int k = a.r.NextInt(1, 4); k > 0; k--) { float x = a.r.NextFloat(0.8f, a.W - 0.8f), z = a.r.NextFloat(0.8f, a.D - 0.8f); if (a.Libre(x, z, 0.9f)) a.Planter("buisson", x, z, a.r.NextFloat(0.5f, 0.85f)); }
        }

        // Les tombes en rangs, la tête au couchant ou non selon le terrain, autour d'un calvaire ; des ifs aux angles.
        static void Cimetiere(Atelier a)
        {
            float porte = a.Clore("muret_", 1); float2 c = new float2(porte, a.D * 0.64f); a.Mettre("calvaire", c.x, c.y, 0, 1.35f); for (float z = 0.6f; z < c.y - 1.2f; z += 0.9f) a.Garder(porte, z, 0.45f);
            a.Planter("if", 1.7f, a.D - 1.7f, a.r.NextFloat(0.72f, 0.95f)); a.Planter("if", a.W - 1.7f, a.D - 1.7f, a.r.NextFloat(0.72f, 0.95f)); if (a.W > 16) a.Planter("tilleul", a.W - 2.6f, 2.6f, 0.62f); else a.Planter("if", a.W - 1.5f, 1.5f, 0.6f);
            for (float z = 2.1f; z <= a.D - 1.5f; z += 3) for (float x = 1.4f; x <= a.W - 1.2f; x += 1.65f) if (a.Chance(0.8f) && a.Libre(x, z, 0.7f)) a.Mettre("tombe_" + a.r.NextInt(3), x + a.r.NextFloat(-0.1f, 0.1f), z + a.r.NextFloat(-0.15f, 0.15f), 0, 0.72f, 5);
            for (int k = 0; k < 3; k++) if (a.Chance(0.6f)) a.Semer("buis_boule", 0.5f, 0.6f); if (a.Chance(0.6f)) a.Semer("corbeaux", 0.7f, 0.6f);
        }

        // Le jardin de l'infirmier : des carrés bordés de planches, un puits à balancier, une haie autour.
        static void Simples(Atelier a)
        {
            float porte = a.Clore(a.D > 9 ? "haie_haute" : "haie_taillee", 1); float2 b = new float2(1.25f, 1.25f); a.Garder(porte, 0.8f, 0.6f); if (a.W > 9 && a.D > 9) a.Mettre("puits_a_balancier", a.W - 2.3f, a.D - 4.6f, 0, 1.0f);
            if (a.W > 9 && a.D > 9) { a.Garder(a.W - 2.3f, a.D - 2.6f, 1.2f); } a.Mettre("banc_de_pierre", b.x + 0.2f, a.D / 2, -90, 0.7f); int nx = math.max(2, (int)((a.W - 2.6f) / 2.95f)), nz = math.max(2, (int)((a.D - 2.6f) / 2.95f));
            for (int j = 0; j < nz; j++) for (int i = 0; i < nx; i++) { float x = math.lerp(b.x + 1.35f, a.W - b.x - 1.35f, nx == 1 ? 0.5f : i / (nx - 1f)), z = math.lerp(b.y + 1.35f, a.D - b.y - 1.35f, nz == 1 ? 0.5f : j / (nz - 1f)); if (a.Libre(x, z, 1.15f)) a.Mettre("carre_de_simples", x, z, 90 * a.r.NextInt(4), 1.2f); }
            foreach (float x in new[] { porte - 1.15f, porte + 1.15f }) if (a.Libre(x, 0.95f, 0.4f)) a.Mettre("buis_boule", x, 0.95f, 0, 0.45f); if (a.Chance(0.5f)) a.Semer("rosiers", 0.6f, 1.1f); if (a.Chance(0.4f)) a.Semer("chat", 0.3f, 1.1f);
        }

        // Une fontaine au milieu, quatre carrés de fleurs bordés de buis, une tonnelle au fond : le plaisir du château.
        static void JardinNoble(Atelier a)
        {
            float porte = a.Clore("haie_taillee", 1), cx = porte, cz = (a.D - 2.6f) / 2 + 0.3f; a.Mettre("fontaine_de_jardin", cx, cz, 0, 1.25f); for (float z = 0.7f; z < a.D - 3.4f; z += 0.9f) if (math.abs(z - cz) > 1.7f) a.Garder(cx, z, 0.5f); for (float x = 0.9f; x < a.W - 0.8f; x += 0.9f) if (math.abs(x - cx) > 1.7f) a.Garder(x, cz, 0.5f);
            a.Rang("tonnelle", 1.0f, a.W - 1.0f, a.D - 1.75f);
            foreach (int i in new[] { -1, 1 }) foreach (int j in new[] { -1, 1 })
            {
                // Un quart du jardin : du buis taillé à ses angles, des rangs de fleurs ou de simples dedans.
                float x0 = i < 0 ? 0.95f : cx + 0.95f, x1 = i < 0 ? cx - 0.95f : a.W - 0.95f, z0 = j < 0 ? 0.95f : cz + 0.95f, z1 = j < 0 ? cz - 0.95f : a.D - 3.3f; if (x1 - x0 < 2.4f || z1 - z0 < 1.6f) continue;
                foreach (float x in new[] { x0 + 0.35f, x1 - 0.35f }) foreach (float z in new[] { z0 + 0.35f, z1 - 0.35f }) if (a.Libre(x, z, 0.3f)) a.Mettre(j < 0 ? "buis_cone" : "buis_boule", x, z, 0, 0.36f);
                int nx = (int)math.floor((x1 - x0 - 0.7f) / 2.5f), nz = (int)math.floor((z1 - z0 - 0.7f) / 2.5f);
                if (nx > 0 && nz > 0) for (int q = 0; q < nx * nz; q++)
                    {
                        float x = x0 + (q % nx + 0.5f) * (x1 - x0) / nx, z = z0 + (q / nx + 0.5f) * (z1 - z0) / nz; if (((q % nx + q / nx + i) & 1) == 0) { if (a.Libre(x, z, 1.1f)) a.Mettre("carre_de_simples", x, z, 90 * a.r.NextInt(4), 1.15f); continue; }
                        foreach (float e in new[] { -0.62f, 0.62f }) if (a.Libre(x, z + e, 0.55f)) { a.Module("planche_fleurs", x, z + e, 0); a.Garder(x, z + e, 0.56f); } a.Mettre("rosiers", x - 1.05f, z, 90, 0.2f);
                    }
                else for (float z = z0 + 1.0f; z <= z1 - 0.8f; z += 1.45f) a.Rang(k => (k & 1) == 0 ? "planche_fleurs" : "planche_herbes", x0 + 0.5f, x1 - 0.5f, z);
            }
            foreach (float x in new[] { cx - 2.1f, cx + 2.1f }) a.Mettre("banc_de_pierre", x, cz + (x < cx ? 0.9f : -0.9f) * 0, x < cx ? -90 : 90, 0.5f); if (a.Chance(0.6f)) a.Semer("pigeons", 0.6f, 1);
        }

        // La coque qu'on répare, les filets qui sèchent, ce qu'une barque apporte ou emporte. Au milieu, on va au ponton.
        static void Debarcadere(Atelier a)
        {
            for (float z = 0; z < a.D + 0.5f; z += 0.8f) a.Garder(a.W / 2, z, z < 1 ? 1.4f : 0.6f); bool gauche = a.Chance(0.5f); a.Mettre("barque_retournee", gauche ? 2.5f : a.W - 2.5f, a.D - 1.5f, 90, 1.15f, 7); a.Garder(gauche ? 1.2f : a.W - 1.2f, a.D - 1.5f, 1.1f); a.Garder(gauche ? 3.8f : a.W - 3.8f, a.D - 1.5f, 1.1f);
            a.Mettre("filets", gauche ? a.W - 2.2f : 2.2f, a.D - 1.0f, 0, 1.3f, 6); a.Semer("ballots", 0.85f, 0.3f, a.W - 0.3f, 0.1f, a.D - 1.6f, 0, 20); foreach (string piece in new[] { "tonneau", "panier_1", "caisse_0", "panier_0", "tonneau", "seau" }) if (a.Chance(0.85f)) a.Semer(piece, piece == "caisse_0" ? 0.45f : 0.36f, 0.2f);
            if (a.Chance(0.6f)) a.Semer("chien_0", 0.5f, 0.2f); a.Semer("oie_" + a.r.NextInt(2), 0.4f, 0.2f); a.Semer("oie_" + a.r.NextInt(2), 0.4f, 0.2f);
        }

        // Le bassin couvert, le linge qui sèche à côté, le cuvier et les paniers. On s'agenouille tout autour du bassin.
        const float BASSIN = 2.4f, PORTE_DU_LAVOIR = 3.2f; // on y descend à côté du bassin, pas contre lui
        static void Lavoir(Atelier a)
        {
            float x = a.W - 3.4f; a.Mettre("lavoir", x, a.D - 2.1f, 0, BASSIN); a.Mettre("linge", 2.5f, a.D - 0.7f, 0, 1.15f, 5); a.Garder(1.2f, a.D - 0.7f, 0.8f); a.Garder(3.8f, a.D - 0.7f, 0.8f); a.Garder(PORTE_DU_LAVOIR, 0.4f, 1.4f); a.Garder(PORTE_DU_LAVOIR + 1.4f, 1.4f, 0.7f); for (float z = 0.4f; z < a.D; z += 0.8f) a.Garder(x - BASSIN - 0.5f, z, 0.6f);
            foreach (string piece in new[] { "cuvier", "panier_1", "panier_0", "tonneau_d_eau", "seau", "seau" }) a.Semer(piece, piece == "cuvier" ? 0.65f : piece == "tonneau_d_eau" ? 0.42f : 0.32f, 0.2f, x - BASSIN, 0.1f, a.D - 0.2f);
        }

        // ---------- Les arbres de personne ----------

        void Boisements()
        {
            // Un grand arbre à côté de l'église, de la croix et du puits, s'il en reste la place.
            foreach (var c in site.Communs)
            {
                if (c.Sorte != "eglise" && c.Sorte != "croix" && c.Sorte != "puits" && c.Sorte != "fontaine") continue; float2 m = P(c.Milieu); uint h = Hacher(m, 110);
                for (int k = 0; k < 90; k++) { float t = k * 2.4f + Part(h) * 6.28f, loin = 4 + k * 0.17f; float2 p = m + loin * new float2(math.cos(t), math.sin(t)); if (!Reste.Tout(p, new float2(1, 0), -1.6f, 1.6f, -1.6f, 1.6f)) continue; Planter("tilleul", p, c.Sorte == "eglise" ? 1 : 0.7f, 3.4f); break; }
            }
            // Au bord des chemins, d'un côté ou de l'autre, par longues rangées trouées.
            foreach (var r in site.Rues)
            {
                if (r.Sorte != "chemin" && r.Sorte != "sentier") continue; float reste = 0;
                for (int i = 0; i + 1 < r.Axe.Length; i++)
                {
                    float2 a = P(r.Axe[i]), b = P(r.Axe[i + 1]); float long_ = math.distance(a, b); if (long_ < 0.1f) continue; float2 d = (b - a) / long_; float x = reste;
                    for (; x < long_; x += 7.5f + 5 * Part(Hacher(a + d * x, 111)))
                        foreach (float cote in new[] { -1f, 1f })
                        {
                            float2 p = a + d * x + new float2(-d.y, d.x) * (cote * (r.LargeurM / 2 + 2.2f)); uint h = Hacher(p, 112); if (noise.snoise(p * 0.014f + cote * 9) < -0.12f || Part(h) < 0.2f || !Reste.Tout(p, d, -0.8f, 0.8f, -0.4f, 0.8f)) continue;
                            float t = Part(math.hash(new uint2(h, 3))); Planter(t < 0.45f ? "frene" : t < 0.7f ? "tilleul" : t < 0.97f ? "fruitier" : "houx", p, 0.55f + 0.4f * Part(math.hash(new uint2(h, 4))), 1.6f);
                        }
                    reste = x - long_;
                }
            }
            // Au bord de l'eau, les têtards ; un pont et ses rampes restent dégagés.
            for (int i = 0; i + 1 < site.Eau.Length; i++)
            {
                float2 a = P(site.Eau[i]), b = P(site.Eau[i + 1]); float long_ = math.distance(a, b); if (long_ < 0.1f) continue; float2 d = (b - a) / long_;
                for (float x = 0; x < long_; x += 4.6f) foreach (float cote in new[] { -1f, 1f })
                    {
                        uint h = Hacher(a + d * x + cote, 113); float2 p = a + d * (x + 3 * Part(h)) + new float2(-d.y, d.x) * (cote * (site.LargeurDeLEau / 2 + 2.6f + 2.4f * Part(math.hash(new uint2(h, 5))))); if (noise.snoise(p * 0.02f + cote * 5) < -0.05f || math.distance(p, P(cadrage.MilieuDesRives)) > cadrage.Rives || Barre(p) || Scenes.Any(q => q.niveau.HasValue && math.distance(q.Milieu, p) < q.largeur / 2 + 2.5f)) continue;
                        Arbres.Add(new Pied { espece = Part(math.hash(new uint2(h, 6))) < 0.72f ? "saule" : "buisson", ou = p, taille = 0.75f + 0.45f * Part(math.hash(new uint2(h, 7))) });
                    }
            }
            // Dans les recoins, par taches, ce qui pousse tout seul : le buisson, le houx, un fruitier de semis, un jeune frêne.
            var (bas, haut) = Reste.Bornes;
            for (float y = bas.y; y < haut.y; y += 2.9f) for (float x = bas.x; x < haut.x; x += 2.9f)
                {
                    var c = new float2(x, y); uint h = Hacher(c, 114); float2 p = c + 2.9f * new float2(Part(h), Part(math.hash(new uint2(h, 8)))); int z = ZoneDe(p); if (z < 0 || !Reste.Tout(p, new float2(1, 0), -0.7f, 0.7f, -0.7f, 0.7f)) continue; bool dedans = DansLesMurs(z); if (!dedans && foyers.All(f => math.distance(f, p) > PRES_DES_MAISONS + 25)) continue;
                    float tache = noise.snoise(p * 0.045f) + 0.5f * noise.snoise(p * 0.13f + 4); if (Part(math.hash(new uint2(h, 9))) > (dedans ? 0.2f : 0.12f) + 0.3f * tache) continue;
                    float t = Part(math.hash(new uint2(h, 10))), e = Part(math.hash(new uint2(h, 11))); bool seul = Reste.Tout(p, new float2(1, 0), -1.8f, 1.8f, -1.8f, 1.8f);
                    if (seul && t < 0.2f) Planter(t < 0.13f ? "fruitier" : "frene", p, t < 0.13f ? 0.6f + 0.45f * e : 0.42f + 0.3f * e, 1.8f); else Planter(t < 0.93f ? "buisson" : "houx", p, 0.45f + 0.6f * e, 0.6f);
                }
        }
        void Planter(string espece, float2 p, float taille, float prend) { Arbres.Add(new Pied { espece = espece, ou = p, taille = taille }); Reste.Fermer(p, prend); Reste.Fermer(p, 0.75f, SolLibre.PLEIN); }

        // Vrai si un arbre du bord de l'eau gênerait un pont, une rue, une maison ou un champ.
        bool Barre(float2 p)
        {
            foreach (var q in site.Ponts) if (math.distance(P(q.Milieu), p) < q.Arches * Ouvrages.ARCHE / 2 + 9) return true; foreach (var c in site.Communs) if (math.distance(P(c.Milieu), p) < 13) return true;
            foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) { float2 a = P(r.Axe[i]), e = P(r.Axe[i + 1]) - a; if (math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e)))) < r.LargeurM / 2 + 1.4f) return true; }
            foreach (var l in site.Lots) { float2 q = p - P(l.A); float x = math.dot(q, P(l.Vers)), z = math.dot(q, P(l.VersLeFond)); if (x > -1.5f && x < l.Largeur + 1.5f && z > -2 && z < l.Fond + 1.5f) return true; }
            foreach (var c in site.Champs) if (SolLibre.Dedans(c.Contour.Select(P).ToArray(), p)) return true; return false;
        }
    }
}
