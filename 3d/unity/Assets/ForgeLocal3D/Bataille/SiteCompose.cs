using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Montagne;
using Forge.Pont;
using Unity.Collections;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // Le site d'une ville que le jeu ne dessine pas, composé de ce que la bataille en sert : son relief, son ruisseau, ses bois, ses murs, ses portes, ses rues et ses maisons sont ceux
    // du monde. Ce qu'il y ajoute ne pèse sur rien : des cours, des églises, des quartiers, les chemins et les champs d'alentour. `CiteDeMontagne` la dresse ensuite comme celle qu'un site
    // décrit. La même place a toujours le même site, et rien n'en revient au monde.
    public sealed class SiteCompose
    {
        const float PAS = 5;                                    // entre deux points du relief
        const float TOUR = 260, LISIERE = 40;                   // la campagne au-delà du champ, et ce qu'elle garde du relief servi avant de rejoindre les alentours
        const float VALLON = 170, CASE_DE_BOIS = 20;            // ce que le ruisseau creuse de part et d'autre ; le côté d'une case de bois
        const float PARVIS = 5.5f, SEUIL_DES_RUES = 0.8f;       // devant une église ; ce qu'une chose laisse au bord d'une rue
        const int HABITANTS_PAR_EGLISE = 4500, EGLISES_AU_PLUS = 5; const float ENTRE_EGLISES = 130;
        const float SANS_HAIE = 260;                            // devant les murs, là où l'assaillant se range et court, un champ n'a pas de haie

        public readonly SiteLu Site; public readonly PlanLu Plan; public readonly CiteLue Cite; public readonly Cadrage Cadrage;

        readonly ChampDeCombat champ; readonly PlaceAssaillie place; readonly uint graine; readonly float demi, altitude, rayon; readonly int cote; readonly float[] sol; readonly Vector3[] eau;

        // `alentours` : l'image de `Alentours.Image`, que l'horizon montrera ; la ville y prend son altitude.
        public SiteCompose(BatailleLue b, Texture2D alentours)
        {
            champ = b.Champ; place = champ.Place ?? throw new ArgumentException("une bataille en rase campagne n'a pas de ville à composer", nameof(b)); graine = math.hash(new int2((int)b.CellId, 1400)) | 1;
            foreach (var p in place.Contour) rayon = math.max(rayon, math.length((float2)p)); float2 large = new float2(champ.Largeur, champ.Profondeur) / 2; cote = 2 * (int)math.ceil((math.cmax(large) + TOUR) / PAS) + 1; demi = (cote - 1) * PAS / 2;

            var loin = alentours.GetPixelData<ushort>(0); float somme = 0; for (int j = -4; j <= 4; j++) for (int i = -4; i <= 4; i++) somme += Lointain.Lire(loin, Alentours.COTE, new float2(i, j) / 4 * large); altitude = somme / 81 - champ.Altitudes.Average();
            float Nature(float2 p)
            {
                float part = 1 - math.smoothstep(0, 1, math.saturate(math.cmax((math.abs(p) - large - LISIERE) / (demi - large - LISIERE)))); return altitude + math.lerp(part < 1 ? Lointain.Lire(loin, Alentours.COTE, p) - altitude : 0, part > 0 ? Servie(p) : 0, part);
            }
            eau = champ.Eau == null || champ.Eau.Length < 2 ? new Vector3[0] : ReliefDeBataille.Couler(champ.Eau, Nature, demi, graine);
            sol = new float[cote * cote]; for (int j = 0; j < cote; j++) for (int i = 0; i < cote; i++) { var p = new float2(i, j) * PAS - demi; sol[j * cote + i] = Creuser(p, Nature(p)); }

            Site = new SiteLu
            {
                CellId = b.CellId, Nom = place.Nom ?? "", Coin = new Vector2(-demi, -demi), Pas = PAS, Cote = cote, Hauteurs = sol, PasDuTerrain = 2 * demi, Terrain = new[] { "1" }, NomDeLEau = "", LargeurDeLEau = champ.LargeurDeLEau, Eau = eau,
                NomDeLaForteresse = "", EtapesDeLaForteresse = new string[0], BoisDes = 4, EtapeDeLEnceinte = place.Muree ? 1 : 0,
            };
            Border(); Percer(); Ceindre(); Boiser(); Cultiver(); var maisons = Batir();
            var place_ = Site.Place.Select(p => new PointLocal(p.x, p.y)).ToList();
            Plan = new PlanLu(b.CellId, b.Tick, new List<RueDuPlan>(), new List<ParcelleDuPlan>(), new List<BatimentDuPlan>(), new BaseDuPlan(place_, new List<RueDeBase>(), maisons));
            Cite = new CiteLue { CellId = b.CellId, Habitants = place.Habitants, Tick = b.Tick, Nom = Site.Nom, Date = b.Date, Enceinte = Site.EtapeDeLEnceinte, Maitre = b.Camps.First(c => !c.Assaillant).Maison };
            Cadrage = new Cadrage { Altitude = altitude, CoinDuCiel = new Vector2(-rayon - 60, -rayon - 60), CoteDuCiel = 2 * (rayon + 60), Milieu = place.Coeur, Rayon = rayon + 12, MilieuDesRives = place.Coeur, Rives = rayon + 420, SansHaie = rayon + SANS_HAIE, Horizon = alentours };
        }

        // ---------- Le relief ----------

        // L'altitude que le monde sert, entre ses points : une courbe qui passe par chacun d'eux.
        float Servie(float2 p)
        {
            float Point(int i, int j) => champ.Altitudes[math.clamp(j, 0, champ.Lignes - 1) * champ.Colonnes + math.clamp(i, 0, champ.Colonnes - 1)];
            float Courbe(float a, float b, float c, float d, float t) => b + 0.5f * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)));
            float2 g = (p + new float2(champ.Largeur, champ.Profondeur) / 2) / champ.PasM, f = math.frac(g); int2 i0 = (int2)math.floor(g); float4 r = default;
            for (int k = 0; k < 4; k++) r[k] = Courbe(Point(i0.x - 1, i0.y - 1 + k), Point(i0.x, i0.y - 1 + k), Point(i0.x + 1, i0.y - 1 + k), Point(i0.x + 2, i0.y - 1 + k), f.x); return Courbe(r.x, r.y, r.z, r.w, f.y);
        }

        // La distance d'un point au ruisseau, et l'altitude de l'eau au plus près. Son cours va du sud au nord : on n'en regarde que ce qui passe à cette hauteur.
        float Rive(float2 p, out float niveau)
        {
            const int AUTOUR = 30; niveau = 0; float d = 1e9f; if (eau.Length < 2) return d; int a = 0, b = eau.Length - 1; while (b - a > 1) { int m = (a + b) / 2; if (eau[m].y <= p.y) a = m; else b = m; }
            for (int i = math.max(0, a - AUTOUR); i < math.min(eau.Length - 1, a + AUTOUR); i++) { float2 u = P(eau[i]), e = P(eau[i + 1]) - u; float t = math.saturate(math.dot(p - u, e) / math.max(1e-6f, math.lengthsq(e))), k = math.distance(p, u + e * t); if (k < d) { d = k; niveau = math.lerp(eau[i].z, eau[i + 1].z, t); } }
            return d;
        }

        // Le vallon où coule le ruisseau : une berge, puis un versant qui s'adoucit. `ReliefDuSite` creuse le lit.
        float Creuser(float2 p, float h)
        {
            float rive = Rive(p, out float niveau); if (rive > VALLON) return h; float hors = math.max(0, rive - champ.LargeurDeLEau / 2 - 3), versant = niveau + 1.6f + 0.24f * hors + 0.0016f * hors * hors, t = math.saturate(0.5f + 0.5f * (versant - h) / 2.4f);
            return math.max(math.lerp(versant, h, t) - 2.4f * t * (1 - t), niveau + 0.55f - 0.2f * hors);
        }

        // Le sol tel qu'il est posé, eau creusée.
        float Sol(float2 p) { float2 g = math.clamp((p + demi) / PAS, 0, cote - 1.001f), f = math.frac(g); int k = (int)g.y * cote + (int)g.x; return math.lerp(math.lerp(sol[k], sol[k + 1], f.x), math.lerp(sol[k + cote], sol[k + cote + 1], f.x), f.y); }
        float Pente(float2 p, float d) => math.length(new float2(Sol(p + new float2(d, 0)) - Sol(p - new float2(d, 0)), Sol(p + new float2(0, d)) - Sol(p - new float2(0, d)))) / (2 * d);
        static float2 P(Vector2 v) => new float2(v.x, v.y);
        static float2 P(Vector3 v) => new float2(v.x, v.y);
        Vector3 Au(float2 p) => new Vector3(p.x, p.y, Sol(p));
        float Hasard(int rang, uint sel) => (math.hash(new uint3((uint)rang + 1, sel, graine)) & 0xffffff) / 16777216f;

        // ---------- Les rues et les chemins ----------

        // La grand-place : la bande où le monde dit qu'on se dispute la ville.
        float2 long_, travers; float demiPlace, largeurDePlace;
        void Border()
        {
            float2 coeur = place.Coeur; long_ = new float2(1, 0); demiPlace = 14; largeurDePlace = 16; float loin = 0;
            foreach (var v in place.Voies) if (v.Genre == GenreDeVoie.Coeur) { largeurDePlace = math.max(largeurDePlace, v.Largeur); foreach (var q in v.Points) { float2 e = P(q) - coeur; if (math.length(e) > loin) { loin = math.length(e); long_ = e / loin; } } }
            demiPlace = math.max(demiPlace, loin); travers = new float2(-long_.y, long_.x); float2 x = long_ * demiPlace, y = travers * largeurDePlace / 2; Site.Place = new Vector2[] { coeur - x - y, coeur + x - y, coeur + x + y, coeur - x + y };
        }

        // Dans les murs, les rues du monde. Une rue de porte est pavée, les autres sont de terre. Dehors, un chemin par porte : il en sort droit, puis il tourne un peu, jusqu'au bord du site ; un pont l'attend au ruisseau.
        void Percer()
        {
            foreach (var v in place.Voies) if (v.Genre == GenreDeVoie.Rue && v.Points.Length > 1) Site.Rues.Add(new RueDuSite { Nom = "", Sorte = v.Largeur >= 5.5f ? "principale" : "ruelle", Quartier = "bourg", LargeurM = v.Largeur, Axe = v.Points.Select(p => Au(p)).ToArray() });
            foreach (var porte in place.Portes)
            {
                float2 dehors = math.normalizesafe(porte.Face, new float2(0, 1)), ici = porte.Point; float cap = math.atan2(dehors.y, dehors.x), droit = cap; var points = new List<float2> { ici, ici + dehors * 14, ici + dehors * 32 }; ici = points[2];
                for (int k = 0; k < 400 && math.cmax(math.abs(ici)) < demi + 24; k++) { cap += 0.085f * noise.snoise(new float2(k * 0.13f, porte.Rang * 17 + graine % 991)); cap = math.clamp(cap, droit - 0.5f, droit + 0.5f); ici += 12 * new float2(math.cos(cap), math.sin(cap)); points.Add(ici); }
                Site.Rues.Add(new RueDuSite { Nom = "", Sorte = "chemin", Quartier = "faubourg", LargeurM = 5.2f, Axe = points.Select(Au).ToArray() });
                for (int k = 0; k + 1 < points.Count; k++) if (Croiser(points[k], points[k + 1], out float2 q, out float niveau)) { float2 d = math.normalize(points[k + 1] - points[k]); Site.Ponts.Add(new PontDuSite { Nom = "Pont", Milieu = new Vector3(q.x, q.y, niveau + 2.3f), Cap = CiteDeMontagne.Lacet(d), Arches = math.clamp((int)math.ceil((champ.LargeurDeLEau + 5) / Ouvrages.ARCHE), 1, 3) }); break; }
            }
        }

        // Où ce bout de chemin passe l'eau, et l'altitude de l'eau à cet endroit.
        bool Croiser(float2 a, float2 b, out float2 ou, out float niveau)
        {
            ou = default; niveau = 0; float2 r = b - a;
            for (int i = 0; i + 1 < eau.Length; i++)
            {
                float2 c = P(eau[i]), s = P(eau[i + 1]) - c, e = c - a; float bas = r.x * s.y - r.y * s.x; if (math.abs(bas) < 1e-5f) continue; float t = (e.x * s.y - e.y * s.x) / bas, u = (e.x * r.y - e.y * r.x) / bas; if (t < 0 || t > 1 || u < 0 || u > 1) continue;
                ou = a + r * t; niveau = math.lerp(eau[i].z, eau[i + 1].z, u); return true;
            }
            return false;
        }

        // À quelle distance ce point est du bord d'une rue ou d'un chemin, `portee` au plus.
        float LoinDesRues(float2 p, float portee)
        {
            float d = portee; foreach (var r in Site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) { float2 a = P(r.Axe[i]), b = P(r.Axe[i + 1]); float bord = d + r.LargeurM / 2; if (math.any(p < math.min(a, b) - bord) || math.any(p > math.max(a, b) + bord)) continue; float2 e = b - a; d = math.min(d, math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e)))) - r.LargeurM / 2); }
            return d;
        }

        // ---------- Les murs et les quartiers ----------

        static readonly string[] AU_COEUR = { "marchands", "clercs", "nobles", "artisans", "marchands" }, AUX_MURS = { "artisans", "petites gens", "tanneurs", "petites gens", "artisans" };

        // Le mur fait le tour de la ville : son contour redit son premier point au bout. Entre deux portes, un quartier autour de la place et un autre contre le mur ; dehors, la campagne.
        void Ceindre()
        {
            var c = place.Contour; if (place.Muree) { var e = new EnceinteDuSite { Nom = "", Contour = c.Append(c[0]).ToArray() }; foreach (var p in place.Portes) if (!p.Chateau) e.Portes.Add((p.Nom, p.Point)); Site.Enceintes.Add(e); }
            var coupes = new List<int>(); for (int i = 0; i < c.Length; i++) if (place.Portes.Any(p => Vector2.Distance(p.Point, c[i]) < 1)) coupes.Add(i); if (coupes.Count < 2) coupes = new List<int> { 0, c.Length / 3, 2 * c.Length / 3 };
            float2 o = place.Coeur; int depart = (int)(graine % 5);
            foreach (bool coeur in new[] { true, false })
                for (int k = 0; k < coupes.Count; k++)
                {
                    var contour = new List<Vector2> { o }; int fin = coupes[(k + 1) % coupes.Count]; for (int i = coupes[k]; ; i = (i + 1) % c.Length) { contour.Add(math.lerp(o, P(c[i]), coeur ? 0.5f : 1)); if (i == fin) break; }
                    string classe = (coeur ? AU_COEUR : AUX_MURS)[(k + depart) % 5]; Site.Zones.Add(new ZoneDuSite { Nom = classe, Classe = classe, Contour = contour.ToArray() });
                }
            Site.Zones.Add(new ZoneDuSite { Nom = "paysans", Classe = "paysans", Contour = new[] { new Vector2(-demi, -demi), new Vector2(demi, -demi), new Vector2(demi, demi), new Vector2(-demi, demi) } });
        }
        int ZoneDe(float2 p) { for (int i = 0; i < Site.Zones.Count; i++) if (SolLibre.Dedans(Site.Zones[i].Contour.Select(P).ToArray(), p)) return i; return Site.Zones.Count - 1; }

        // ---------- Les bois et les champs ----------

        // Dans le champ, les bois du monde ; au-delà, ce que la pente et l'altitude en laissent. La ville et ses abords sont nus.
        void Boiser()
        {
            int n = (int)math.ceil(2 * demi / CASE_DE_BOIS); Site.PasDuCouvert = CASE_DE_BOIS; Site.Couvert = new string[n]; var ligne = new char[n]; float2 large = new float2(champ.Largeur, champ.Profondeur) / 2;
            for (int j = 0; j < n; j++)
            {
                for (int i = 0; i < n; i++)
                {
                    float2 p = (new float2(i, j) + 0.5f) * CASE_DE_BOIS - demi; float b = 0; foreach (var r in champ.Bois) if (math.distance(p, r.Centre) < r.Rayon + 34) b = math.max(b, math.smoothstep(8, -12, ReliefDeBataille.HorsDuBois(new float3(r.Centre, r.Rayon), p)));
                    float dehors = math.cmax(math.abs(p) - large); if (dehors > 10) { float h = Sol(p), pente = Pente(p, 25), d = math.smoothstep(-0.2f, 0.5f, 0.6f * noise.snoise(p * 0.0021f) + 0.4f * noise.snoise(p * 0.0075f) + 2.2f * (pente - 0.16f) + 0.004f * (h - 330)) * math.smoothstep(1.15f, 0.8f, pente) * math.smoothstep(1650, 1450, h); b = math.max(b, d * math.smoothstep(10, 90, dehors)); }
                    ligne[i] = (char)('0' + (int)math.round(9 * math.saturate(b)));
                }
                Site.Couvert[j] = new string(ligne);
            }
        }
        float Couvert(float2 p) { int n = Site.Couvert.Length; int2 c = math.clamp((int2)((p + demi) / CASE_DE_BOIS), 0, n - 1); return (Site.Couvert[c.y][c.x] - '0') / 9f; }

        // Autour de la ville, des quartiers de labour, chacun dans le sens du chemin qui le dessert, là où la terre est à peu près plate, sèche et sans bois.
        void Cultiver()
        {
            const float MAILLE = 165; int n = (int)math.ceil(demi / MAILLE); string[] cultures = { "chaume", "labour", "semis" }; var pris = new List<float3>(); int rang = 0;
            for (int j = -n; j <= n; j++)
                for (int i = -n; i <= n; i++, rang++)
                {
                    if (Hasard(rang, 20) > 0.8f) continue; float2 m = (new float2(i, j) + new float2(Hasard(rang, 21), Hasard(rang, 22)) * 0.5f - 0.25f) * MAILLE, taille = new float2(50 + 24 * Hasard(rang, 23), 33 + 20 * Hasard(rang, 24)); float ample = math.length(taille);
                    if (math.cmax(math.abs(m)) > demi - ample - 20 || math.length(m) < rayon + ample + 26 || pris.Any(q => math.distance(q.xy, m) < 0.84f * (q.z + ample))) continue;
                    float2 sens = new float2(1, 0); float pres = 1e9f; foreach (var r in Site.Rues) if (r.Sorte == "chemin") for (int k = 0; k + 1 < r.Axe.Length; k++) { float d = math.distance(m, P(r.Axe[k])); if (d < pres) { pres = d; sens = math.normalizesafe(P(r.Axe[k + 1]) - P(r.Axe[k]), sens); } }
                    math.sincos((Hasard(rang, 25) - 0.5f) * 0.4f + (Hasard(rang, 26) < 0.4f ? math.PI / 2 : 0), out float s, out float c); float2 x = new float2(sens.x * c - sens.y * s, sens.x * s + sens.y * c), y = new float2(-x.y, x.x);
                    var coins = new[] { m - x * taille.x - y * taille.y, m + x * taille.x - y * taille.y * (0.8f + 0.3f * Hasard(rang, 27)), m + x * taille.x * (0.85f + 0.25f * Hasard(rang, 28)) + y * taille.y, m - x * taille.x + y * taille.y };
                    bool bon = Pente(m, 40) < 0.14f; for (int k = 0; k <= 8 && bon; k++) for (int l = 0; l <= 6 && bon; l++) { float2 p = math.lerp(math.lerp(coins[0], coins[1], k / 8f), math.lerp(coins[3], coins[2], k / 8f), l / 6f); bon = Couvert(p) < 0.12f && Rive(p, out _) > champ.LargeurDeLEau / 2 + 16 && LoinDesRues(p, 5) > 4; }
                    if (!bon) continue; pris.Add(new float3(m, ample)); Site.Champs.Add(new ChampDuSite { Culture = cultures[(int)(Hasard(rang, 29) * 3) % 3], Contour = coins.Select(q => (Vector2)q).ToArray() });
                }
        }

        // ---------- Les maisons et les églises ----------

        // Ce qui est pris dans les murs, mètre par mètre : les rues, le couloir des défenseurs, ce qui est bâti.
        sealed class Emprises
        {
            readonly bool[] prises; readonly int demi, cote;
            public Emprises(float rayon) { demi = (int)math.ceil(rayon) + 6; cote = 2 * demi; prises = new bool[cote * cote]; }
            int Case(float2 p) { int2 c = (int2)math.floor(p) + demi; return math.any(c < 0) || math.any(c >= cote) ? -1 : c.y * cote + c.x; }
            // Ce point est libre ; hors du plan, il ne l'est pas.
            public bool Libre(float2 p) { int k = Case(p); return k >= 0 && !prises[k]; }
            public void Prendre(float2 p) { int k = Case(p); if (k >= 0) prises[k] = true; }
            // Un rectangle, de `r.xy` à `r.zw` dans le repère de `o` : `u`, et sa gauche.
            static IEnumerable<float2> Points(float2 o, float2 u, float4 r) { float2 v = new float2(-u.y, u.x), n = math.max(1, math.ceil((r.zw - r.xy) / 0.7f)); for (int j = 0; j <= n.y; j++) for (int i = 0; i <= n.x; i++) { float2 q = math.lerp(r.xy, r.zw, new float2(i, j) / n); yield return o + u * q.x + v * q.y; } }
            public bool Libre(float2 o, float2 u, float4 r) { foreach (var p in Points(o, u, r)) if (!Libre(p)) return false; return true; }
            public void Prendre(float2 o, float2 u, float4 r) { foreach (var p in Points(o, u, r)) Prendre(p); }
        }

        // Une église et son clocher : son milieu, vers où va sa nef, ses travées. Dans son repère, le clocher se tient à droite du chœur ; `Pied` les tient tous deux, et son parvis.
        struct Eglise { public float2 milieu, fond; public int travees; public float Demi => travees * 1.5f + 4; public float2 Droite => new float2(fond.y, -fond.x); public float4 Pied => new float4(-6.2f, -Demi - PARVIS, 12.6f, Demi + 0.6f); }

        // Les églises se bâtissent d'abord : la première sur la place, les autres le long des rues, loin l'une de l'autre. Les maisons du monde qui se trouvaient là s'effacent : il ne les sert que pour l'écran.
        List<Eglise> Consacrer()
        {
            var eglises = new List<Eglise>(); int voulues = math.clamp(1 + (int)(place.Habitants / HABITANTS_PAR_EGLISE), 1, EGLISES_AU_PLUS);
            // Rien de ce qu'elle prend ne mord sur une voie, sauf le bord de la rue où elle s'ouvre.
            bool Tient(in Eglise e)
            {
                var r = e.Pied; float2 o = e.milieu, x = e.Droite, z = e.fond; foreach (var coin in new[] { r.xy, r.zy, r.xw, r.zw }) if (!SolLibre.Dedans(place.Contour.Select(P).ToArray(), o + x * coin.x + z * coin.y)) return false;
                foreach (var v in place.Voies) for (int i = 0; i + 1 < v.Points.Length; i++) { float2 a = v.Points[i], b = v.Points[i + 1]; int n = math.max(1, (int)(math.distance(a, b) / 1.5f)); for (int k = 0; k <= n; k++) { float2 q = math.lerp(a, b, k / (float)n) - o; float2 l = new float2(math.dot(q, x), math.dot(q, z)); if (math.all(l > r.xy - v.Largeur / 2 + 0.2f) && math.all(l < r.zw + v.Largeur / 2 + 0.6f)) return false; } }
                foreach (var autre in eglises) if (math.distance(autre.milieu, o) < ENTRE_EGLISES) return false; return true;
            }
            Eglise Devant(float2 bord, float2 fond, int travees) { var e = new Eglise { fond = fond, travees = travees }; e.milieu = bord + fond * (e.Demi + PARVIS + 0.4f); return e; }

            int sens = (graine & 4) == 0 ? 1 : -1; for (float s = 0; s < demiPlace - 6 && eglises.Count == 0; s += 4) foreach (int cote in new[] { sens, -sens }) foreach (int vers in new[] { 1, -1 }) { if (eglises.Count > 0) break; var e = Devant((float2)place.Coeur + long_ * (s * vers) + travers * (cote * largeurDePlace / 2), travers * cote, 6); if (Tient(e)) eglises.Add(e); }
            var bords = new List<(float ordre, float2 ou, float2 fond)>(); for (int k = 0; k < place.Voies.Length; k++)
            {
                var v = place.Voies[k]; if (v.Genre != GenreDeVoie.Rue) continue; for (int i = 0; i + 1 < v.Points.Length; i++) { float2 a = v.Points[i], b = v.Points[i + 1], m = (a + b) / 2; float loin = math.length(m) / rayon; if (math.distance(a, b) < 20 || loin > 0.8f) continue; float2 d = math.normalize(b - a), n = new float2(-d.y, d.x) * (Hasard(k, 30) < 0.5f ? 1 : -1); bords.Add((Hasard(k * 31 + i, 31), m + n * v.Largeur / 2, n)); bords.Add((1 + Hasard(k * 31 + i, 32), m - n * v.Largeur / 2, -n)); }
            }
            foreach (var (_, ou, fond) in bords.OrderBy(q => q.ordre)) { if (eglises.Count >= voulues) break; var e = Devant(ou, fond, eglises.Count == 0 ? 6 : 4); if (Tient(e)) eglises.Add(e); }
            for (int k = 0; k < eglises.Count; k++)
            {
                var e = eglises[k]; float cap = math.degrees(math.atan2(e.fond.x, e.fond.y)); float2 clocher = e.milieu + e.Droite * 8.4f - e.fond * 5.5f; string nom = "Église " + (k + 1);
                Site.Communs.Add(new OuvrageDuSite { Sorte = "eglise", Nom = nom, Milieu = e.milieu, Cap = cap, Travees = e.travees }); Site.Communs.Add(new OuvrageDuSite { Sorte = "clocher", Nom = "Clocher " + (k + 1), Milieu = clocher, Cap = cap, Travees = 4, Niveaux = k == 0 ? 7 : 5 });
            }
            if (eglises.Count > 0) Site.Communs.Add(new OuvrageDuSite { Sorte = "croix", Nom = "Croix de la place", Milieu = (float2)place.Coeur + long_ * (demiPlace - 5) - travers * (sens * (largeurDePlace / 2 - 4)), Cap = 15 }); return eglises;
        }

        // Les maisons du monde, une par lot. Deux voisines d'une même rangée se touchent : le jeu que le monde laisse entre elles devient leur mur mitoyen, et l'une prend un peu sur l'autre, pour que deux façades ne soient pas pareilles.
        List<MaisonDeBase> Batir()
        {
            var eglises = Consacrer(); var prises = new Emprises(rayon); var gardees = new List<MaisonTracee>();
            foreach (var v in place.Voies) for (int i = 0; i + 1 < v.Points.Length; i++) { float2 a = v.Points[i], b = v.Points[i + 1]; float l = math.distance(a, b); if (l > 0.01f) prises.Prendre(a, (b - a) / l, new float4(0, -v.Largeur / 2 - 0.3f, l, v.Largeur / 2 + 0.3f)); }
            foreach (var e in eglises) prises.Prendre(e.milieu, e.Droite, e.Pied);
            foreach (var m in place.Maisons)
            {
                float2 u = math.normalizesafe(m.Sens, new float2(1, 0)); bool libre = true; foreach (var e in eglises) for (int k = 0; k < 9 && libre; k++) { float2 q = P(m.Milieu) + u * ((k % 3 - 1) * m.Facade / 2) + new float2(-u.y, u.x) * ((k / 3 - 1) * m.Profondeur / 2) - e.milieu, l = new float2(math.dot(q, e.Droite), math.dot(q, e.fond)); libre = math.any(l < e.Pied.xy - 0.8f) || math.any(l > e.Pied.zw + 0.8f); }
                if (libre) gardees.Add(m);
            }

            int n = gardees.Count; var debut = new float2[n]; var fin = new float2[n]; var sens = new float2[n];
            for (int k = 0; k < n; k++) { var m = gardees[k]; float2 u = sens[k] = math.normalizesafe(m.Sens, new float2(1, 0)), devant = P(m.Milieu) - new float2(-u.y, u.x) * m.Profondeur / 2; debut[k] = devant - u * m.Facade / 2; fin[k] = devant + u * m.Facade / 2; }
            for (int i = 0; i < n; i++) for (int j = 0; j < n; j++) if (i != j && math.distance(fin[i], debut[j]) < 1.3f && math.dot(sens[i], sens[j]) > 0.975f) { float2 mitoyen = (fin[i] + debut[j]) / 2 + math.normalize(sens[i] + sens[j]) * (2 * Hasard(i, 40) - 1); fin[i] = mitoyen; debut[j] = mitoyen; break; }

            var bases = new List<MaisonDeBase>(); var profondeurs = new float[n];
            for (int k = 0; k < n; k++) { profondeurs[k] = gardees[k].Profondeur - 1.9f * Hasard(k, 41); float l = math.distance(debut[k], fin[k]); prises.Prendre(debut[k], (fin[k] - debut[k]) / l, new float4(0, 0, l, profondeurs[k] + 0.2f)); }
            for (int k = 0; k < n; k++)
            {
                float2 a = debut[k], b = fin[k]; float l = math.distance(a, b), p = profondeurs[k], cour = 0; float2 u = (b - a) / l, v = new float2(-u.y, u.x); while (cour < 17 && prises.Libre(a, u, new float4(0.5f, p + cour + 0.8f, l - 0.5f, p + cour + 1.6f))) cour += 1; if (cour < 3) cour = 0; else prises.Prendre(a, u, new float4(0, p, l, p + cour));
                int zone = ZoneDe((a + b) / 2 + v * p / 2); string classe = Site.Zones[zone].Classe; float riche = classe == "nobles" ? 0.95f : classe == "marchands" || classe == "clercs" ? 0.75f : classe == "artisans" ? 0.45f : 0.2f, sort = Hasard(k, 42), metier = Hasard(k, 43); bool passante = LoinDesGrandesRues((a + b) / 2) < 2.5f;
                Site.Lots.Add(new LotDuSite { Rang = k, A = a, B = b, Profondeur = p, Fond = p + cour, Quartier = "bourg", Usage = metier < (passante ? 0.5f : 0.12f) ? "echoppe" : metier > 0.9f && classe != "nobles" && classe != "marchands" ? "etable" : "logis", Foyers = 1, Niveau = sort < riche * 0.45f ? 3 : sort < 0.35f + riche * 0.6f ? 2 : 1, Etages = gardees[k].Etages, Zone = zone, Classe = classe, Pignon = Hasard(k, 44) < 0.55f });
                PointLocal L(float2 q) => new PointLocal(q.x, q.y); bases.Add(new MaisonDeBase(new List<PointLocal> { L(a), L(b), L(b + v * p), L(a + v * p) }, 1, k));
            }
            return bases;
        }

        // À quelle distance ce point est du bord d'une rue pavée ou de la place.
        float LoinDesGrandesRues(float2 p)
        {
            float2 q = p - (float2)place.Coeur, hors = math.max(math.abs(new float2(math.dot(q, long_), math.dot(q, travers))) - new float2(demiPlace, largeurDePlace / 2), 0); float d = math.length(hors);
            foreach (var r in Site.Rues) if (r.Sorte == "principale") for (int i = 0; i + 1 < r.Axe.Length; i++) { float2 a = P(r.Axe[i]), e = P(r.Axe[i + 1]) - a; d = math.min(d, math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e)))) - r.LargeurM / 2); } return d;
        }
    }
}
