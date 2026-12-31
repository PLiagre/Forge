using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Où l'assiégeant d'une place s'est installé : ses machines à portée du mur et hors de celle des arbalètes, son camp plus loin, dans une clairière. Le côté, les hommes et les machines sont
    // ceux du monde ; le reste se tire du site seul, si bien que la ville qu'on visite et l'assaut qu'on y livre montrent le même camp. Une machine de plus prend une place qui l'attendait : les
    // autres et les tentes restent où elles sont. C'est un décor : rien n'en revient au monde.
    public sealed class PlanDuSiege
    {
        // Une machine : le milieu du dessus de sa plate-forme, et son lacet. Elle tire du côté de son −z.
        public struct Engin
        {
            public float3 ou; public float cap, creux; // `creux` : de combien le sol descend sous elle
            public float3 Au(float x, float y, float z) { math.sincos(math.radians(cap), out float s, out float c); return ou + new float3(x * c + z * s, y, z * c - x * s); }
        }
        // Ce que quelqu'un fait à partir d'un moment de son tour, de 0 à 1. `cap` : vers où il regarde, en radians. `pas`, `porte` : comment il y vient et ce qu'il porte en venant ; nul : il marche les mains vides.
        public struct Etape { public float quand; public float3 ou; public float cap; public string geste, charge, pas, porte; }
        // Quelqu'un du camp : ses étapes d'un tour, qui dure ce que dure celui de sa machine, ou `tour` secondes s'il n'en sert aucune. Il va à pied de l'une à l'autre.
        public sealed class Homme { public int corps, engin = -1; public float tour = 60, phase; public Etape[] etapes; }

        // Hors de portée des arbalètes du mur, les machines ; plus loin encore, le camp. Derrière les machines, là où l'armée range ses cavaliers, rien.
        public const float HORS_DE_TRAIT = 205, A_COUVERT = 235;
        const float DEVANT = 244, DERRIERE = 330, DE_COTE = 120, ENTRE_MACHINES = 24, CREUX = 3.1f;           // où une machine se cherche une place, en mètres depuis le milieu du pan ; ce que sa plate-forme rattrape de pente
        static readonly float4 CAVALIERS = new float4(-75, 287, 75, 317);                                       // le long du mur, puis en s'en éloignant
        const int TENTES_AU_PLUS = 192, PAR_LOTS = 24, EMPLACEMENTS = 5; const float HOMMES_PAR_TENTE = 10, SOL_D_UNE_TENTE = 78; // en mètres carrés, avec sa part d'allées
        const float RAIDE = 0.27f, ALLEE = 2.4f, MAILLE = 4;                                                   // la pente où l'on ne monte plus une tente ; ce qui reste libre autour d'un îlot de tentes ; le grain de la recherche et de la clairière

        public readonly List<Engin> Engins = new List<Engin>();
        public readonly List<Detail> Tentes = new List<Detail>(), Objets = new List<Detail>();                  // ce qui porte les couleurs de l'assiégeant, et le reste
        public readonly List<float3> Feux = new List<float3>();
        public readonly List<Homme> Gens = new List<Homme>();
        public readonly List<ReliefDuSite.Aire> Aires = new List<ReliefDuSite.Aire>();                          // la terre que l'armée foule : ses allées, ses machines, le chemin de l'un aux autres
        public float2 Camp { get; private set; }                                                                // le milieu du camp : la tente du chef
        public float2 Bas { get; private set; } = float.MaxValue; public float2 Haut { get; private set; } = float.MinValue; // le rectangle où l'on a défriché
        public int NombreDeTentes { get; private set; }

        readonly SiteLu site; readonly SolLibre libre; readonly Func<float, float, float> sol; readonly float2 pan, dehors, travers; readonly List<(float2 a, float2 b)> murs = new List<(float2, float2)>(); readonly List<Emprise> pris = new List<Emprise>(); readonly Dictionary<int2, float> clairiere = new Dictionary<int2, float>(); readonly uint graine; int reserves; Random r;

        // Combien de tentes pour tant d'hommes : par lots, pour que quelques déserteurs ne déplacent pas le camp.
        public static int TentesPour(int hommes) => hommes <= 0 ? 0 : hommes < HOMMES_PAR_TENTE * PAR_LOTS ? math.max(6, PAR_LOTS / 2) : math.min(TENTES_AU_PLUS, (int)math.round(hommes / HOMMES_PAR_TENTE / PAR_LOTS) * PAR_LOTS);

        // `enceinte` : celle qui est debout. `camp` : le rang du pan devant lequel le monde dit que l'assiégeant campe. `sol` : le terrain tel qu'il est posé.
        public PlanDuSiege(SiteLu site, EnceinteDuSite enceinte, Func<float, float, float> sol, int camp, int tentes, int machines)
        {
            var c = enceinte.Contour; if (camp < 0 || camp + 1 >= c.Length) throw new ArgumentOutOfRangeException(nameof(camp), camp, "l'enceinte n'a pas de pan de ce rang"); this.site = site; this.sol = sol; for (int i = 0; i + 1 < c.Length; i++) murs.Add((P(c[i]), P(c[i + 1])));
            travers = math.normalize(murs[camp].b - murs[camp].a); dehors = new float2(travers.y, -travers.x); pan = (murs[camp].a + murs[camp].b) / 2; graine = math.hash(new int3((int)site.CellId, (int)math.round(pan.x / 30), (int)math.round(pan.y / 30))); // le contour tourne vers la gauche : la campagne est à sa droite

            float portee = DERRIERE + 420; float2 u = travers * 340, v0 = pan + dehors * 150, v1 = pan + dehors * portee; float2 bas = math.min(math.min(v0 - u, v0 + u), math.min(v1 - u, v1 + u)), haut = math.max(math.max(v0 - u, v0 + u), math.max(v1 - u, v1 + u)); libre = new SolLibre(site, bas, haut);
            Armer(machines); r = Tirage(0); if (tentes > 0) Camper(tentes);
            for (int k = 0; k < pris.Count; k++) if (k < Engins.Count || k >= reserves) Defricher(pris[k], 6.5f); foreach (var e in Engins) Relier(e);
        }
        Random Tirage(uint sel) => new Random(math.max(1u, math.hash(new uint2(graine, sel))));

        static float2 P(UnityEngine.Vector2 v) => new float2(v.x, v.y);
        static float2 Pied(float2 a, float2 b, float2 p) { float2 e = b - a; return a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e))); }
        float LoinDesMurs(float2 p) { float d = float.MaxValue; foreach (var (a, b) in murs) d = math.min(d, math.distance(p, Pied(a, b, p))); return d; }
        float Sol(float2 p) => sol(p.x, p.y);
        float2 Pente(float2 p, float d) => new float2(Sol(p + new float2(d, 0)) - Sol(p - new float2(d, 0)), Sol(p + new float2(0, d)) - Sol(p - new float2(0, d))) / (2 * d);
        // Le lacet d'une pièce dont la façade, son −z, regarde par là ; et son axe x.
        public static float Face(float2 avant) => math.degrees(math.atan2(-avant.x, -avant.y));
        static float2 Axe(float cap) { math.sincos(math.radians(cap), out float s, out float c); return new float2(c, -s); }
        static float2 Tourner(float2 d, float angle) { math.sincos(angle, out float s, out float c); return new float2(d.x * c - d.y * s, d.x * s + d.y * c); }
        static float Vers(float2 d) => math.atan2(d.x, d.y);
        static Emprise Carre(float2 c, float2 le, float demiX, float demiZ) => new Emprise { origine = c, sens = le, bornes = new float4(-demiX, -demiZ, demiX, demiZ) };

        // ---------- Les machines ----------

        // La pierre part toujours du même geste, à quarante-cinq degrés : une machine se place là où ce geste la mène au mur, sur le sol le plus plat, le plus près de l'axe du pan.
        void Armer(int machines)
        {
            var places = new List<(float cout, float2 p, float haut, float creux, float cap)>(); float but = Sol(pan) + 5; machines = math.min(machines, EMPLACEMENTS);
            for (int large = 0; large < 3 && reserves < EMPLACEMENTS; large++, Poster(places, machines), places.Clear()) // un terrain qui ne s'y prête pas : on cherche plus au large, puis l'on étaie plus haut
                for (float f = DEVANT - 14 * large; f <= DERRIERE + 20 * large; f += 3) for (float l = -DE_COTE * math.min(2, 1 + large); l <= DE_COTE * math.min(2, 1 + large); l += 3)
                    {
                        if (l > CAVALIERS.x && l < CAVALIERS.z && f > CAVALIERS.y && f < CAVALIERS.w) continue; float2 p = pan + dehors * f + travers * l; if (LoinDesMurs(p) < HORS_DE_TRAIT) continue;
                        float cap = Face(math.normalize(pan - p)); float2 x = Axe(cap); if (!libre.Tout(p, x, -6, 6, -13, 11)) continue; float haut = float.MinValue, bas = float.MaxValue;
                        for (int j = 0; j <= 5; j++) for (int i = 0; i <= 3; i++) { float h = Sol(p + x * math.lerp(-4.2f, 4.2f, i / 3f) + new float2(-x.y, x.x) * math.lerp(-6.2f, 7.2f, j / 5f)); haut = math.max(haut, h); bas = math.min(bas, h); }
                        if (haut - bas > (large < 2 ? CREUX : 2 * CREUX)) continue; float d = math.distance(p, pan), v = math.sqrt(9.81f * d * d / math.max(1, d + haut + TirDeTrebuchet.AXE + TirDeTrebuchet.OuIlPart.y - but)); places.Add((math.abs(v - TirDeTrebuchet.Vitesse) * 0.12f + (haut - bas) * 0.3f + math.abs(l) * 0.002f, p, haut, haut - bas, cap));
                    }
        }
        void Poster(List<(float cout, float2 p, float haut, float creux, float cap)> places, int machines)
        {
            places.Sort((a, b) => a.cout.CompareTo(b.cout));
            foreach (var (_, p, haut, creux, cap) in places)
            {
                if (reserves == EMPLACEMENTS) break; if (pris.Any(q => math.distance(q.origine, p) < ENTRE_MACHINES || math.abs(math.dot(q.origine - p, travers)) < ENTRE_MACHINES * 0.8f)) continue; pris.Add(Carre(p, Axe(cap), 9.4f, 13)); if (reserves++ >= machines) continue;
                var e = new Engin { ou = new float3(p.x, haut + 0.05f, p.y), cap = cap, creux = creux }; Engins.Add(e); r = Tirage((uint)Engins.Count); Garnir(e, Engins.Count - 1); Fouler(pris[reserves - 1], -1.5f, 0.72f);
            }
        }

        // Autour d'une machine : des mantelets devant, ses pierres du côté où l'on monte de plain-pied sur sa plate-forme, son bois de l'autre, et ceux qui la servent.
        void Garnir(Engin e, int rang)
        {
            float2 Au(float x, float z) => e.Au(x, 0, z).xz; float gauche = math.abs(Sol(Au(6.5f, 3)) - e.ou.y) < math.abs(Sol(Au(-6.5f, 3)) - e.ou.y) ? 1 : -1;
            for (int k = -1; k <= 1; k++) Objet("mantelet_" + r.NextInt(2), Au(k * 3.3f + r.NextFloat(-0.3f, 0.3f), -11.2f + math.abs(k) * 1.1f + r.NextFloat(-0.4f, 0.4f)), e.cap + k * 15 + r.NextFloat(-5, 5));
            for (int k = 0; k < 3; k++) Objet("tas_de_boulets", Au(gauche * (6.3f + 0.5f * (k & 1)), 4.4f - 2.3f * k), r.NextFloat(0, 360)); Objet(r.NextBool() ? "equarris" : "grumes", Au(-gauche * 7.4f, 4.5f), e.cap + 90 + r.NextFloat(-14, 14)); Objet("chevalets", Au(-gauche * 8.4f, -1.5f), e.cap + 90 + r.NextFloat(-20, 20)); Objet("tonneau_d_eau", Au(gauche * 5.9f, 7.6f), r.NextFloat(0, 360)); Objet("sacs_en_tas", Au(-gauche * 6.2f, 8.4f), e.cap + r.NextFloat(-30, 30));

            // Deux de chaque côté au treuil, qui s'écartent avant le coup ; un qui porte la pierre ; un qui tire la corde de la détente ; un qui commande ; un charpentier.
            float avant = Vers(math.normalize(pan - e.ou.xz)); Etape A(float quand, float x, float z, float vers, string geste, string charge = null, bool dessus = true) { float2 p = Au(x, z); return new Etape { quand = quand, ou = new float3(p.x, dessus ? e.ou.y : Sol(p), p.y), cap = avant + math.radians(vers), geste = geste, charge = charge }; }
            foreach (float s in new[] { 1f, -1f }) foreach (float z in new[] { 4.15f, 2.35f }) Servir(rang, PeupleDeLaCite.OUVRIER, A(0, s * (z > 3 ? 1.2f : 3.4f), z > 3 ? 9.6f : 8.9f, z > 3 ? -s * 70 : 0, z > 3 ? "parler" : "debout", null, false), A(TirDeTrebuchet.AMARRE, s * 1.35f, z, z > 3.2f ? 0 : 180, "puiser"), A(TirDeTrebuchet.TENU + 0.01f, s * (z > 3 ? 1.2f : 3.4f), z > 3 ? 9.6f : 8.9f, 0, "debout", null, false));
            Servir(rang, PeupleDeLaCite.OUVRIER, A(0, gauche * 7.6f, 0.6f, 90 * gauche, "debout", null, false), A(TirDeTrebuchet.TENU + 0.02f, gauche * 5.6f, 2.6f, 90 * gauche, "maconner", null, false), A(TirDeTrebuchet.TENU + 0.07f, gauche * 1.15f, -0.8f, -90 * gauche, "maconner", "pierre"), A(TirDeTrebuchet.CHARGE + 0.03f, gauche * 7.6f, 0.6f, -90 * gauche, "debout", null, false));
            Servir(rang, PeupleDeLaCite.HOMME, A(0, -gauche * 5.6f, 6.1f, 40 * gauche, "debout", null, false), A(TirDeTrebuchet.CHARGE + 0.06f, -gauche * 3.3f, 6.3f, 20 * gauche, "debout"), A(TirDeTrebuchet.DETACHE - 0.012f, -gauche * 3.3f, 6.3f, 20 * gauche, "puiser"));
            Servir(rang, PeupleDeLaCite.HOMME, A(0, gauche * 6.6f, -6.2f, 0, "debout", null, false), A(0.02f, gauche * 6.6f, -6.2f, -140 * gauche, "parler", null, false), A(TirDeTrebuchet.CHARGE, gauche * 6.6f, -6.2f, -120 * gauche, "vendre", null, false), A(TirDeTrebuchet.DETACHE, gauche * 6.6f, -6.2f, 0, "debout", null, false));
            Servir(rang, PeupleDeLaCite.OUVRIER, A(0, -gauche * 7.5f, -1.0f, -90 * gauche, r.NextBool() ? "scier" : "marteler", null, false));
        }
        void Servir(int engin, int corps, params Etape[] etapes) { if (etapes[0].geste == "scier") etapes[0].charge = "scie"; else if (etapes[0].geste == "marteler") etapes[0].charge = "hache"; Gens.Add(new Homme { corps = corps, engin = engin, etapes = etapes }); }

        // ---------- Le camp ----------

        // Le meilleur sol à couvert : de la place, peu de pente, pas trop loin, et pas de l'autre côté de la ville. L'eau, les chemins et les maisons restent libres ; les bois tombent.
        void Camper(int tentes)
        {
            float rayon = math.sqrt(tentes * SOL_D_UNE_TENTE / math.PI), cout = float.MaxValue; float2 ou = pan + dehors * (DERRIERE + 20 + rayon * 1.2f);
            for (float f = CAVALIERS.w + 12 + rayon * 1.2f; f <= DERRIERE + 260; f += 10) for (float l = -230; l <= 230; l += 10)
                {
                    float2 c = pan + dehors * f + travers * l; if (LoinDesMurs(c) < A_COUVERT + rayon * 1.1f) continue; float ouvert = 0, pente = 0; const int N = 72;
                    for (int k = 0; k < N; k++) { float a = k * 2.39996f, d = rayon * 1.05f * math.sqrt((k + 0.5f) / N); float2 p = c + d * new float2(math.cos(a), math.sin(a)); float s = math.length(Pente(p, 5)); pente += s / N; if (libre.Libre(p) && s < RAIDE) ouvert += 1f / N; }
                    float ici = 3.2f * (1 - ouvert) + 6 * pente + 0.004f * (f - DERRIERE) + 0.0022f * math.abs(l); if (ici < cout) { cout = ici; ou = c; }
                }
            // Où l'on essaie de poser un îlot : du milieu vers les bords, le plat d'abord ; un peu de hasard fait les allées de travers.
            float portee = rayon * 1.9f; var essais = new List<(float cout, float2 p)>(); float2 vers = math.normalize(pan - ou), le = new float2(-vers.y, vers.x); uint sel = r.NextUInt();
            for (float y = -portee; y <= portee; y += MAILLE) for (float x = -portee; x <= portee; x += MAILLE)
                { float2 p = ou + new float2(x, y) + 1.6f * (new float2(math.hash(new float3(x, y, sel % 97)) & 1023, math.hash(new float3(y, x, sel % 89)) & 1023) / 511.5f - 1), q = p - ou; float pente = math.length(Pente(p, 6)); if (pente > RAIDE || !libre.Libre(p) || LoinDesMurs(p) < A_COUVERT) continue; essais.Add((math.length(new float2(math.dot(q, le) / 1.3f, math.dot(q, vers))) + 90 * pente + 5 * noise.snoise(p * 0.05f), p)); }
            essais.Sort((a, b) => a.cout.CompareTo(b.cout));

            Placer(essais, 11.5f, 12.5f, p => vers, Chef); Placer(essais, 11, 8.5f, Selon, Parc); int mal = 0;
            for (int k = 0; NombreDeTentes < tentes && mal < 12; k++)
            {
                int avant = NombreDeTentes, quoi = r.NextInt(100); bool fait;
                if (k % 11 == 7) fait = Placer(essais, 11, 8.5f, Selon, Parc); else if (quoi < 46) { int n = r.NextInt(6, 10); float d = Rayon(n) + 2.2f; fait = Placer(essais, d, d, p => math.normalizesafe(Camp - p, vers), (p, u) => Rond(p, u, n)); } else { int n = r.NextInt(3, 6); fait = Placer(essais, n * LARGE / 2 + 0.6f, 7.2f, Selon, (p, u) => Ruelle(p, u, n)); }
                if (!fait || NombreDeTentes == avant) mal++;
            }
            foreach (var e in pris.Skip(reserves)) { Fouler(e, 1.2f, 0.7f); Fouler(e, 6, 0.36f); } Clore(vers); Decouvrir(rayon);
        }

        // Les rangs suivent la courbe du terrain quand il penche, et le mur quand il est plat.
        float2 Selon(float2 p) { float2 g = Pente(p, 9); float s = math.length(g); float2 u = s > 0.05f ? new float2(-g.y, g.x) / s : travers; if (math.dot(u, travers) < 0) u = -u; return Tourner(u, r.NextFloat(-0.12f, 0.12f)); }

        // Pose un îlot au premier endroit où il tient : tout son sol est libre, aux quatre cinquièmes au moins, et rien n'y est encore.
        bool Placer(List<(float cout, float2 p)> essais, float demiX, float demiZ, Func<float2, float2> sens, Action<float2, float2> dresser)
        {
            foreach (var (_, p) in essais)
            {
                bool loin = true; foreach (var q in pris) if (q.Distance(p) < math.min(demiX, demiZ)) { loin = false; break; } if (!loin) continue; float2 u = sens(p); var e = Carre(p, u, demiX + ALLEE / 2, demiZ + ALLEE / 2); foreach (var q in pris) if (Emprise.Touchent(e, Elargir(q, ALLEE / 2))) { loin = false; break; } if (!loin) continue;
                int bon = 0; for (int j = 0; j < 5; j++) for (int i = 0; i < 5; i++) { float2 q = e.Ou(math.lerp(-demiX, demiX, i / 4f), math.lerp(-demiZ, demiZ, j / 4f)); if (libre.Libre(q) && LoinDesMurs(q) > A_COUVERT) bon++; } if (bon < 20) continue;
                pris.Add(Carre(p, u, demiX, demiZ)); dresser(p, u); return true;
            }
            return false;
        }
        static Emprise Elargir(Emprise e, float de) { e.bornes += new float4(-de, -de, de, de); return e; }

        const float LARGE = 6.5f, VENT = 24; // d'un milieu de tente à l'autre, cordes comprises
        static float Rayon(int places) => LARGE / 2 / math.tan(math.PI / places) + 1.6f;

        // Des tentes en rond autour d'un feu, l'entrée vers lui ; une place reste ouverte, du côté du chef. Celle du fond est ronde : c'est celle du capitaine.
        void Rond(float2 p, float2 ouverture, int places)
        {
            float rayon = Rayon(places); for (int k = 1; k < places; k++) { float2 d = Tourner(ouverture, 2 * math.PI * k / places + r.NextFloat(-0.05f, 0.05f)), ou = p + d * (rayon + r.NextFloat(-0.25f, 0.35f)); if (k == places / 2) { if (Tente("tente_ronde", ou, Face(-d) + r.NextFloat(-6, 6))) Drapeau(ou + Tourner(-d, 0.9f) * 3.3f); } else Tente("tente_longue_" + r.NextInt(2), ou, Face(-d) + r.NextFloat(-5, 5)); }
            Feu(p + r.NextFloat2(-0.5f, 0.5f), rayon > 8 ? 4 : 3, math.atan2(ouverture.y, ouverture.x)); float2 la = Tourner(ouverture, 2 * math.PI * (places / 2 + 0.5f) / places); Faisceau(p + la * (rayon - 3.4f)); if (rayon > 7.5f) { Faisceau(p + Tourner(la, 2.1f) * (rayon - 3.6f)); Bagage(p + Tourner(la, -1.4f) * (rayon - 3.2f)); }
            Bagage(p + Tourner(la, 3.6f) * (rayon - 2.6f));
        }

        // Deux rangs de tentes qui se font face le long d'une allée.
        void Ruelle(float2 p, float2 le, int tentes)
        {
            float2 v = new float2(-le.y, le.x); for (int s = -1; s <= 1; s += 2) for (int k = 0; k < tentes; k++) Tente("tente_longue_" + r.NextInt(2), p + le * ((k - (tentes - 1) / 2f) * LARGE + r.NextFloat(-0.25f, 0.25f)) + v * s * (5.2f + r.NextFloat(-0.3f, 0.3f)), Face(-v * s) + r.NextFloat(-4, 4));
            float bout = tentes * LARGE / 2; Drapeau(p + le * (bout - 0.6f) + v * r.NextFloat(-1, 1)); Feu(p + le * r.NextFloat(-1.5f, 1.5f), 3, r.NextFloat(0, 6)); Faisceau(p - le * (bout * 0.55f) + v * r.NextFloat(-1, 1)); Bagage(p + le * bout * 0.55f + v * r.NextFloat(-1.4f, 1.4f));
            if (r.NextFloat() < 0.45f) { Objet("linge", p - le * (bout - 1.2f) + v * 1.5f, Face(le) + r.NextFloat(-9, 9)); }
        }

        // La tente du chef regarde la place ; devant elle, son feu, ses bannières et de quoi tenir conseil.
        void Chef(float2 p, float2 vers)
        {
            Camp = p; float2 le = new float2(-vers.y, vers.x); float cap = Face(vers); float2 A(float x, float z) => p + le * x - vers * z; Tente("pavillon_du_chef", A(0, 5.2f), cap, 4.6f, 3.1f); foreach (float s in new[] { 1f, -1f }) { Tente("tente_ronde", A(s * 8.1f, 6.4f), cap + s * 16); Drapeau(A(s * 2.6f, -1.4f)); Faisceau(A(s * 5.2f, -0.5f)); }
            Feu(A(0.4f, -6.2f), 4, 0.4f); Objet("banc", A(-6.4f, -5.2f), cap + 80); Objet("caisse_0", A(-5.4f, -5.6f), cap + 12); Bagage(A(7.8f, -5.5f)); Objet("bagages_1", A(9.2f, -8), r.NextFloat(0, 360));
            foreach (float s in new[] { 1f, -1f }) Rester(PeupleDeLaCite.HOMME, A(s * 1.9f, 0.6f), Vers(vers), "debout"); Rester(PeupleDeLaCite.HOMME, A(4.1f, -3.6f), Vers(-le), "parler"); Rester(PeupleDeLaCite.HOMME, A(2.7f, -3.8f), Vers(le), "debout"); Rester(PeupleDeLaCite.HOMME, A(3.3f, -5.0f), Vers(-vers), "vendre");
        }

        // Les chariots, les bêtes et ce que l'armée mange.
        void Parc(float2 p, float2 le)
        {
            float2 v = new float2(-le.y, le.x); string[] chars = { "chariot_bache", "charrette", "charrette_de_foin", "charrette_de_tonneaux", "charrette" }; int de = r.NextInt(chars.Length); for (int k = 0; k < 4; k++) Objet(chars[(de + k) % chars.Length], p + le * (k * 3.4f - 8.6f) + v * (4.6f + r.NextFloat(-0.5f, 0.5f)), Face(v) + r.NextFloat(-9, 9));
            for (int k = 0; k < 6; k++) Objet(k == 4 ? "mulet_bate" : "cheval_" + r.NextInt(2), p + le * (k * 2.15f - 8.8f + r.NextFloat(-0.25f, 0.25f)) - v * (4.4f + r.NextFloat(-0.4f, 0.4f)), Face(-v) + r.NextFloat(-16, 16)); Objet("foin", p + le * 5.6f - v * 5.6f, r.NextFloat(0, 360)); Objet("foin", p + le * 7.7f - v * 4.1f, r.NextFloat(0, 360)); Objet("boeufs", p + le * 8.4f + v * 3.4f, Face(-le) + r.NextFloat(-30, 30));
            Objet("tonneaux_en_pile", p + le * 7.6f + v * 0.2f, Face(le) + r.NextFloat(-12, 12)); Objet("sacs_en_tas", p + le * 5.2f + v * 0.5f, r.NextFloat(0, 360)); Objet("ballots", p + le * 3.2f - v * 0.2f, r.NextFloat(0, 360)); Objet("tonneau_d_eau", p - le * 9.8f - v * 0.6f, 0);
            Rester(PeupleDeLaCite.HOMME, p + le * 1.2f - v * 1.6f, Vers(-v), "parler"); Rester(PeupleDeLaCite.OUVRIER, p + le * 6.4f - v * 3.6f, Vers(new float2(0.2f, -1)), "maconner"); Marcher(PeupleDeLaCite.OUVRIER, p + le * 5.0f - v * 0.9f, p - le * 9 + v * 0.8f, "porter", "sac");
        }

        // Les fanions flottent tous du même côté, à peu près : celui du vent.
        void Drapeau(float2 p) => Objet("fanion_du_camp", p, VENT + r.NextFloat(-16, 16), Tentes); void Faisceau(float2 p) => Objet("faisceau_d_armes", p, r.NextFloat(0, 360), Tentes);
        void Bagage(float2 p) { string[] quoi = { "bagages_0", "bagages_1", "sacs_en_tas", "tonneau", "caisse_1", "buches_1" }; Objet(quoi[r.NextInt(quoi.Length)], p, r.NextFloat(0, 360)); }

        // Un chaudron sur son feu, un banc ou deux, du bois, et qui s'y tient.
        void Feu(float2 p, int monde, float vers)
        {
            float cap = r.NextFloat(0, 360); if (!Objet("chaudron_du_camp", p, cap)) return; Feux.Add(new float3(p.x, Sol(p) + 0.12f, p.y)); float2 d = new float2(math.cos(vers), math.sin(vers)); int assis = 0;
            for (int k = 0; k < 2; k++)
            {
                float2 vue = Tourner(d, 1.9f + k * 2.3f), ou = p + vue * 2.05f; if (!Objet("banc", ou, Face(-vue))) continue; float2 le = new float2(-vue.y, vue.x);
                for (int s = -1; s <= 1; s += 2) if (assis < monde - 1 && r.NextFloat() < 0.75f) { Rester(PeupleDeLaCite.HOMME, ou + le * 0.36f * s, Vers(-vue), "assis"); assis++; }
            }
            Objet("attelage_fagot", p + Tourner(d, 0.6f) * 1.9f, r.NextFloat(0, 360)); float2 cuit = Tourner(d, -0.5f); Rester(r.NextFloat() < 0.35f ? PeupleDeLaCite.FEMME : PeupleDeLaCite.HOMME, p + cuit * 1.15f, Vers(-cuit), r.NextFloat() < 0.6f ? "maconner" : "debout"); // il nourrit le feu, ou veille au grain
            if (monde > 3) { float2 q = Tourner(d, 0.9f); Rester(PeupleDeLaCite.HOMME, p + q * 2.6f, Vers(-q), "debout"); Marcher(PeupleDeLaCite.OUVRIER, p + d * 2.4f, p + d * r.NextFloat(14, 22), "porter", "fagot"); }
        }

        void Rester(int corps, float2 p, float cap, string geste, string charge = null) { if (libre.Libre(p)) Gens.Add(new Homme { corps = corps, phase = r.NextFloat(), etapes = new[] { new Etape { ou = new float3(p.x, Sol(p), p.y), cap = cap, geste = geste, charge = charge } } }); }
        // Il porte quelque chose d'ici à là, souffle, et revient les mains vides. Il ne va que tout droit, là où rien n'est posé.
        void Marcher(int corps, float2 la, float2 de, string charge, string quoi)
        {
            float l = math.distance(la, de); for (float s = 0; s <= l; s += 1) if (!libre.Libre(math.lerp(la, de, s / l))) return; float cap = Vers(math.normalize(la - de));
            Gens.Add(new Homme { corps = corps, phase = r.NextFloat(), tour = 2 * l / 1.15f + 26, etapes = new[] { new Etape { quand = 0, ou = new float3(la.x, Sol(la), la.y), cap = cap, geste = "maconner", pas = charge, porte = quoi }, new Etape { quand = 0.5f, ou = new float3(de.x, Sol(de), de.y), cap = cap + math.PI, geste = "maconner" } } });
        }

        // ---------- La palissade ----------

        // Du côté de la place, une palissade tire droit d'un îlot avancé à l'autre ; un passage y reste devant la tente du chef, que des chevaux de frise resserrent. Devant elle, un glacis où l'on a abattu les arbres.
        void Clore(float2 vers)
        {
            const float A_COTE = 5.5f, MODULE = 3, GLACIS = 46; var coins = new List<float2>(); foreach (var e in pris.Skip(reserves)) foreach (var q in new[] { e.bornes.xy, e.bornes.zy, e.bornes.xw, e.bornes.zw }) coins.Add(e.Ou(q.x, q.y)); if (coins.Count < 4) return;
            var tour = Enveloppe(coins); int n = tour.Count; float2 D(int k) => math.normalize(tour[(k + 1) % n] - tour[k % n]); float2 N(int k) { float2 d = D(k); return new float2(d.y, -d.x); }
            // Chaque côté qui regarde la place s'écarte des tentes ; deux côtés voisins se rejoignent là où leurs droites se coupent.
            float2 Sommet(int k) { float2 u = N(k + n - 1), v = N(k); return tour[k % n] + (u + v) * A_COTE / math.max(0.5f, 1 + math.dot(u, v)); }
            for (int k = 0; k < n; k++)
            {
                if (math.dot(N(k), vers) < 0.12f) continue; float2 p0 = Sommet(k), p1 = Sommet(k + 1), d = D(k), dehors = N(k); float l = math.distance(p0, p1), porte = math.dot(Camp - p0, d) + math.dot(Camp - p0, dehors) / math.min(-0.2f, math.dot(vers, dehors) * -1) * math.dot(vers, d); int modules = (int)(l / MODULE);
                for (int i = 0; i < modules; i++)
                {
                    float x = (i + 0.5f) * MODULE + (l - modules * MODULE) / 2; float2 p = p0 + d * x; float passage = math.abs(x - porte); if (passage < 5) { if (passage < 1.6f) porteDuCamp = p + dehors * 4; if (passage > 2.1f) { Objet("chevaux_de_frise", p + dehors * 3.2f, Face(dehors) + r.NextFloat(-14, 14)); Rester(PeupleDeLaCite.HOMME, p - dehors * 1.1f, Vers(dehors), "debout"); } continue; }
                    if (LoinDesMurs(p) < A_COUVERT - 12 || math.length(Pente(p, 3)) > 0.5f || !Objet("palissade_" + (r.NextInt(4) == 0 ? 1 : 0), p, Face(dehors))) continue; pris.Add(Carre(p, d, 1.5f, 0.8f));
                }
                Eclaircir(Carre((p0 + p1) / 2 + dehors * GLACIS / 2, d, l / 2 + 8, GLACIS / 2), vers);
            }
        }
        // L'enveloppe convexe de ces points, dans le sens contraire des aiguilles d'une montre.
        static List<float2> Enveloppe(List<float2> points)
        {
            var p = points.OrderBy(q => q.x).ThenBy(q => q.y).ToList(); var h = new List<float2>(); float Croix(float2 o, float2 a, float2 b) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
            for (int passe = 0; passe < 2; passe++) { int debut = h.Count; foreach (var q in passe == 0 ? p : Enumerable.Reverse(p)) { while (h.Count >= debut + 2 && Croix(h[h.Count - 2], h[h.Count - 1], q) <= 1e-4f) h.RemoveAt(h.Count - 1); h.Add(q); } h.RemoveAt(h.Count - 1); } return h;
        }

        // ---------- Poser ----------

        // Une tente suit la pente dans sa longueur ; en travers, son bas de toile rattrape ce qu'il peut, et elle s'enterre du reste.
        bool Tente(string piece, float2 p, float cap, float demiX = 2.4f, float demiZ = 1.4f)
        {
            float2 x = Axe(cap), z = new float2(-x.y, x.x); for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) if (!libre.Libre(p + x * demiX * i + z * demiZ * j)) return false; if (math.length(Pente(p, 3)) > RAIDE) return false;
            NombreDeTentes++; return Objet(piece, p, cap, Tentes, demiX, demiZ, 0.15f);
        }

        // Pose une pièce sur le sol, couchée dans sa pente le long de son x. `jupe` : ce qui descend sous elle, et comble le creux.
        bool Objet(string piece, float2 p, float cap, List<Detail> dans = null, float demiX = 0.8f, float demiZ = 0.6f, float jupe = 0.05f)
        {
            if (!libre.Libre(p)) return false; float2 x = Axe(cap), z = new float2(-x.y, x.x); float a = Sol(p - x * demiX), b = Sol(p + x * demiX), c = Sol(p - z * demiZ), d = Sol(p + z * demiZ), h = (a + b + c + d) / 4 - math.max(0, math.abs(d - c) / 2 - jupe);
            (dans ?? Objets).Add(new Detail { piece = piece, raison = "siège", ou = new float3(p.x, h, p.y), cap = cap, pente = (b - a) / (2 * demiX) }); return true;
        }

        // ---------- La terre foulée ----------

        void Fouler(Emprise e, float autour, float passage) { e = Elargir(e, autour); Aires.Add(new ReliefDuSite.Aire { coin = e.Ou(e.bornes.x, e.bornes.y), sens = e.sens, largeur = e.bornes.z - e.bornes.x, fond = e.bornes.w - e.bornes.y, passage = passage }); }

        // Le chemin que ses servants ont tracé d'une machine à la porte du camp, là où rien ne le coupe.
        float2? porteDuCamp;
        void Relier(Engin e)
        {
            if (!porteDuCamp.HasValue) return; float2 a = e.Au(0, 0, 9).xz, b = porteDuCamp.Value, d = b - a; float l = math.length(d); if (l < 20) return; for (float s = 0; s < l; s += 1) { int2 c = (int2)math.floor(a + d * (s / l)) - libre.Coin; if (math.any(c < 0) || math.any(c >= libre.Cote) || libre.Case(c.y * libre.Cote.x + c.x) == SolLibre.PLEIN) return; } // il coupe une route, ni un ruisseau ni un clos
            var bande = Carre((a + b) / 2, d / l, l / 2, 1.3f); Fouler(bande, 0, 0.6f); Defricher(bande, 2.5f);
        }

        // ---------- La clairière ----------

        void Defricher(in Emprise e, float autour)
        {
            Elargir(e, autour).Bords(out float2 bas, out float2 haut); Bas = math.min(Bas, bas); Haut = math.max(Haut, haut); int2 a = (int2)math.floor(bas / MAILLE), b = (int2)math.floor(haut / MAILLE);
            for (int j = a.y; j <= b.y; j++) for (int i = a.x; i <= b.x; i++) { var c = new int2(i, j); float d = e.Distance((new float2(c) + 0.5f) * MAILLE), part = math.saturate((autour + 2 - d) / autour * 1.5f); if (part <= 0) continue; clairiere.TryGetValue(c, out float deja); clairiere[c] = math.max(deja, part); }
        }
        // Un glacis : presque rien au pied de la palissade, de plus en plus d'arbres en s'éloignant.
        void Eclaircir(in Emprise e, float2 vers)
        {
            e.Bords(out float2 bas, out float2 haut); Bas = math.min(Bas, bas); Haut = math.max(Haut, haut); int2 a = (int2)math.floor(bas / MAILLE), b = (int2)math.floor(haut / MAILLE); float fond = e.bornes.w;
            for (int j = a.y; j <= b.y; j++) for (int i = a.x; i <= b.x; i++) { var c = new int2(i, j); float2 q = e.Vers((new float2(c) + 0.5f) * MAILLE); if (math.abs(q.x) > e.bornes.z || math.abs(q.y) > fond) continue; float part = 0.97f - 0.5f * math.saturate((-q.y + fond) / (2 * fond)); clairiere.TryGetValue(c, out float deja); clairiere[c] = math.max(deja, part); }
        }
        // Ses feux et ses machines ont mangé les bois qui le séparaient de la place : du chemin de ronde, on voit son camp. Un arbre tombe là où il dépasserait la ligne qui va du mur à ses premières tentes.
        void Decouvrir(float rayon)
        {
            const float ARBRE = 15, GUET = 9; float2 vers = math.normalize(Camp - pan), le = new float2(-vers.y, vers.x); float loin = math.distance(Camp, pan), pres = loin - rayon, oeil = Sol(pan) + GUET, monte = (Sol(pan + vers * pres) + 1 - oeil) / pres;
            Carre(pan + vers * (80 + loin) / 2, le, rayon * 1.2f + 10, (loin - 80) / 2).Bords(out float2 bas, out float2 haut); Bas = math.min(Bas, bas); Haut = math.max(Haut, haut); int2 a = (int2)math.floor(bas / MAILLE), b = (int2)math.floor(haut / MAILLE);
            for (int j = a.y; j <= b.y; j++) for (int i = a.x; i <= b.x; i++)
                {
                    var c = new int2(i, j); float2 p = (new float2(c) + 0.5f) * MAILLE, q = p - pan; float f = math.dot(q, vers); if (f < 80 || f > loin || (Sol(p) + ARBRE - oeil) / f < monte) continue; float part = 0.94f * math.saturate((rayon * 1.2f * f / loin + 10 - math.abs(math.dot(q, le)) + 5 * noise.snoise(p * 0.03f)) / 16); if (part <= 0) continue;
                    clairiere.TryGetValue(c, out float deja); clairiere[c] = math.max(deja, part);
                }
        }
        // Un arbre qui pousse là est tombé : tous dans le camp, quelques-uns seulement à son bord. `tirage` : le sien, de 0 à 1.
        public bool Tombe(float2 p, float tirage) => clairiere.TryGetValue((int2)math.floor(p / MAILLE), out float part) && tirage < part;
        // L'armée y a posé quelque chose.
        public bool Foule(float2 p) { for (int k = 0; k < pris.Count; k++) if ((k < Engins.Count || k >= reserves) && pris[k].Distance(p) < 3) return true; return false; }
        // Une souche y tient : rien n'est posé dessus.
        public bool Nu(float2 p)
        {
            for (int k = 0; k < pris.Count; k++) if ((k < Engins.Count || k >= reserves && pris[k].bornes.z < 2) && pris[k].Distance(p) < 0.5f) return false; // une machine, un module de palissade
            foreach (var d in Tentes) if (math.distancesq(d.ou.xz, p) < 7.5f) return false; foreach (var d in Objets) if (math.distancesq(d.ou.xz, p) < 3.2f) return false; return true;
        }
    }
}
