using System;
using System.Collections.Generic;
using Forge.Pont;
using Unity.Burst;
using Unity.Collections;
using Unity.Collections.LowLevel.Unsafe;
using Unity.Jobs;
using Unity.Mathematics;

namespace Forge.Bataille
{
    public enum EtatDHomme : byte { EnRang, Fuyard, Tombe, Absent }

    // Un homme de la bataille : où il est, ce qu'il fait. Le monde ne connaît que sa troupe ; lui n'existe que pour l'œil.
    public struct Homme
    {
        public float2 ou, elan; public float cap, hauteur;  // en mètres et en m/s ; son cap en radians, 0 vers le nord ; ce qui le lève au-dessus du sol, sur un mur ou une échelle
        public int troupe, place;                           // sa troupe ; sa place dans ses rangs, tant qu'il en tient une
        public EtatDHomme etat; public byte corps, geste, avant;
        public float temps, tempsAvant, fondu;              // l'instant de son geste, celui du geste qu'il quitte, la part du nouveau
        public float attente, presence;                     // avant son prochain coup ; de 1 à 0 quand il quitte le champ
        public int adversaire; public uint hasard, tirage;  // celui qu'il combat, −1 sinon ; un nombre à lui, qui ne change pas ; un autre, qui change
    }

    // Le sol sous leurs pieds : les altitudes d'un carré, comme la carte graphique les lit.
    public struct Relief
    {
        [ReadOnly] public NativeArray<float> hauteurs; public float2 coin; public float maille; public int cote;
        // L'altitude, et la pente vers l'est et vers le nord.
        public float3 Lire(float2 p)
        {
            float2 g = math.clamp((p - coin) / maille - 0.5f, 0, cote - 1.001f); int2 i = math.min((int2)g, cote - 2); float2 f = g - i; int k = i.y * cote + i.x; float a = hauteurs[k], b = hauteurs[k + 1], c = hauteurs[k + cote], d = hauteurs[k + cote + 1];
            return new float3(math.lerp(math.lerp(a, b, f.x), math.lerp(c, d, f.x), f.y), math.lerp(b - a, d - c, f.y) / maille, math.lerp(c - a, d - b, f.x) / maille);
        }
    }

    // Une troupe telle que ses hommes la voient à cette image.
    public struct TroupeEnMarche
    {
        public int camp, debout, files; public float espacement, ecart;
        public float2 centre, face, elan, arriere;          // `arriere` : vers où ses fuyards s'en vont
        public Attitude attitude; public LieuDeTroupe lieu; public bool engagee, tireurs, montee, victoire;
        public float distance;                              // jusqu'à l'ennemi le plus proche, bord à bord
        public float desordre;                              // ce que chacun s'écarte de sa place, en mètres
        public int chemin, bornes; public float debutDuChemin; // dans une rue, sa file suit un chemin : ses points, et la distance du premier à son milieu
    }

    // Un trait qui part : qui l'a tiré.
    public struct TraitTire { public int homme; }

    // Tous les hommes d'une bataille. Chacun court après sa place dans sa troupe, s'écarte de ses voisins, va au contact de l'ennemi qui
    // est à sa portée et joue le geste de ce qu'il fait. Ce qui est décidé vient du monde : combien d'une troupe tombent ou fuient, et
    // quand. Ici, on choisit seulement lesquels.
    public sealed class HommesDeBataille : IDisposable
    {
        public const float CASE = 2, SOUS_PAS = 0.05f, FONDU = 0.2f;
        public const int GESTES = 17; const int SOUS_PAS_AU_PLUS = 6; // autant que la table de `Soldats`

        public NativeArray<Homme> Tous => tous; public int Nombre => tous.Length; public int Debout(int troupe) => troupes[troupe].debout;
        public NativeArray<TroupeEnMarche> Troupes => troupes;
        public int Premier(int troupe) => premiers[troupe];
        public int Homme(int troupe, int place) => ordre[premiers[troupe] + place]; // qui tient cette place
        public readonly List<int> Traits = new List<int>();                          // ceux qui ont tiré à la dernière image

        NativeArray<Homme> tous, autres; NativeArray<TroupeEnMarche> troupes; NativeArray<GesteCuit> gestes; NativeArray<int> tetes, suivants; NativeArray<Voisin> voisins; NativeQueue<TraitTire> tires; NativeArray<float2> chemins;
        readonly int[] ordre, premiers; readonly float2[] dernieresFaces; readonly float2 coin; readonly int2 cases;

        // Ce que ses voisins lisent d'un homme.
        struct Voisin { public float2 ou; public short camp; public bool monte, debout; }

        // `corpsDe(troupe, rang)` : le corps de l'homme de ce rang d'arrivée dans sa troupe.
        public HommesDeBataille(BatailleLue b, GesteCuit[] table, Func<int, int, int> corpsDe, uint graine = 1)
        {
            int n = 0; premiers = new int[b.Troupes.Length]; for (int i = 0; i < b.Troupes.Length; i++) { premiers[i] = n; n += b.Troupes[i].HommesAuDepart; }
            tous = new NativeArray<Homme>(n, Allocator.Persistent); autres = new NativeArray<Homme>(n, Allocator.Persistent, NativeArrayOptions.UninitializedMemory); troupes = new NativeArray<TroupeEnMarche>(b.Troupes.Length, Allocator.Persistent); gestes = new NativeArray<GesteCuit>(table, Allocator.Persistent);
            suivants = new NativeArray<int>(n, Allocator.Persistent); voisins = new NativeArray<Voisin>(n, Allocator.Persistent); tires = new NativeQueue<TraitTire>(Allocator.Persistent); chemins = new NativeArray<float2>(math.max(1, b.Troupes.Length) * CheminDeTroupe.POINTS, Allocator.Persistent);
            float marge = 160; coin = new float2(-b.Champ.Largeur, -b.Champ.Profondeur) / 2 - marge; cases = (int2)math.ceil((new float2(b.Champ.Largeur, b.Champ.Profondeur) + 2 * marge) / CASE); tetes = new NativeArray<int>(cases.x * cases.y, Allocator.Persistent);
            ordre = new int[n]; dernieresFaces = new float2[b.Troupes.Length];
            for (int i = 0; i < b.Troupes.Length; i++)
                for (int k = 0; k < b.Troupes[i].HommesAuDepart; k++)
                {
                    int h = premiers[i] + k; uint hasard = math.hash(new uint3((uint)i + 1, (uint)k + 1, graine)); ordre[h] = h;
                    tous[h] = new Homme { troupe = i, place = k, etat = EtatDHomme.EnRang, corps = (byte)corpsDe(i, k), presence = 1, fondu = 1, adversaire = -1, hasard = hasard, tirage = hasard | 1, temps = Tirage(hasard, 9) * 4 };
                }
        }

        public void Dispose()
        {
            if (tous.IsCreated) tous.Dispose(); if (autres.IsCreated) autres.Dispose(); if (troupes.IsCreated) troupes.Dispose(); if (gestes.IsCreated) gestes.Dispose(); if (tetes.IsCreated) tetes.Dispose(); if (suivants.IsCreated) suivants.Dispose(); if (voisins.IsCreated) voisins.Dispose(); if (tires.IsCreated) tires.Dispose(); if (chemins.IsCreated) chemins.Dispose();
        }

        // Un nombre de 0 à 1 qui est à cet homme, le même à chaque fois.
        public static float Tirage(uint hasard, uint rang) => (math.hash(new uint2(hasard, rang)) >> 8) / 16777216f;

        // ---------- Les rangs ----------

        // Met la troupe dans l'état du film. Ses rangs se refont quand ses files changent ou qu'elle a tourné d'un quart de tour.
        public void Mettre(int i, in TroupeEnMarche voulue)
        {
            var t = voulue; var avant = troupes[i]; t.debout = avant.debout; t.files = math.max(1, math.min(voulue.files, math.max(1, t.debout))); bool refaire = avant.files > 0 && t.files != math.max(1, math.min(avant.files, math.max(1, t.debout))) || avant.files > 0 && math.dot(dernieresFaces[i], t.face) < 0.2f;
            troupes[i] = t; if (refaire || avant.files == 0) dernieresFaces[i] = t.face; if (refaire) Ranger(i);
        }

        // Pose d'un coup toute la troupe à ses places : au premier instant, ou quand on entre au milieu d'une bataille.
        public void Placer(int i, in TroupeEnMarche t, int debout)
        {
            var u = t; u.debout = debout; u.files = math.max(1, math.min(t.files, math.max(1, debout))); troupes[i] = u; dernieresFaces[i] = u.face;
            for (int p = 0; p < debout; p++)
            {
                int k = ordre[premiers[i] + p]; var h = tous[k]; h.place = p; h.ou = Mouvoir.Tenir(h, u, chemins); h.cap = math.atan2(u.face.x, u.face.y); h.elan = 0; h.etat = EtatDHomme.EnRang; tous[k] = h;
            }
        }

        void Ranger(int i)
        {
            var t = troupes[i]; Rangs.Ranger(ordre, premiers[i], t.debout, t.files, h => tous[h].ou, t.centre, t.face); Numeroter(i, 0);
        }
        void Numeroter(int i, int depuis) { for (int p = depuis; p < troupes[i].debout; p++) { int k = ordre[premiers[i] + p]; var h = tous[k]; if (h.place != p) { h.place = p; tous[k] = h; } } }

        // Le chemin que suit la file d'une troupe dans les rues, de sa queue à sa tête.
        public void Tracer(int i, IReadOnlyList<float2> points) { for (int k = 0; k < math.min(points.Count, CheminDeTroupe.POINTS); k++) chemins[i * CheminDeTroupe.POINTS + k] = points[k]; }

        // Un homme quitte les rangs : il tombe, ou il s'enfuit. Ceux de derrière avancent. Rend son rang dans la bataille, −1 s'il n'en reste pas.
        public int Perdre(int i, bool tombe, float alea)
        {
            var t = troupes[i]; if (t.debout <= 0) return -1; int place = Choisir(i, tombe, alea), k = ordre[premiers[i] + place];
            t.debout = Rangs.Fermer(ordre, premiers[i], t.debout, t.files, place); t.files = math.max(1, math.min(t.files, math.max(1, t.debout))); troupes[i] = t; Numeroter(i, place);
            var h = tous[k]; h.place = -1; h.etat = tombe ? EtatDHomme.Tombe : EtatDHomme.Fuyard; if (tombe) Jouer(ref h, Tirage(h.hasard, 6) < (h.adversaire >= 0 ? 0.35f : 0.6f) ? Mouvement.Mort1 : Mouvement.Mort2, 0); tous[k] = h; return k;
        }

        // Qui tombe : le plus souvent l'un de ceux qui se battent, puis l'un des premiers rangs ; sous les traits, n'importe lequel. Qui fuit : l'un des derniers.
        int Choisir(int i, bool tombe, float alea)
        {
            var t = troupes[i]; int n = t.debout, premier = premiers[i], depart = math.min(n - 1, (int)(alea * n)); if (!tombe) return n - 1 - math.min(n - 1, (int)(alea * math.min(n, t.files * 2)));
            if (t.attitude == Attitude.Deroute || t.attitude == Attitude.Partie) return n - 1 - (int)(alea * alea * (n - 1)); if (!t.engagee) return depart;
            for (int k = 0; k < n; k++) { int p = (depart + k) % n; if (tous[ordre[premier + p]].adversaire >= 0) return p; } return math.min(n - 1, (int)(alea * math.min(n, t.files * 2)));
        }

        // Un fuyard revient dans les rangs, au dernier.
        public bool Revenir(int i)
        {
            var t = troupes[i]; for (int k = premiers[i]; k < premiers[i] + Effectif(i); k++)
            {
                var h = tous[k]; if (h.etat != EtatDHomme.Fuyard && !(h.etat == EtatDHomme.Absent && h.presence < 1)) continue; if (h.etat == EtatDHomme.Absent) h.ou = t.centre - t.face * 12; h.etat = EtatDHomme.EnRang; h.presence = 1; h.place = t.debout; ordre[premiers[i] + t.debout] = k; t.debout++; tous[k] = h; troupes[i] = t; return true;
            }
            return false;
        }
        int Effectif(int i) => (i + 1 < premiers.Length ? premiers[i + 1] : tous.Length) - premiers[i];

        // Pose un mort où il est tombé avant qu'on arrive.
        public void Gesir(int i, float2 ou, float cap)
        {
            var t = troupes[i]; if (t.debout <= 0) return; int k = ordre[premiers[i] + t.debout - 1]; t.debout--; troupes[i] = t; var h = tous[k]; h.place = -1; h.etat = EtatDHomme.Tombe; h.ou = ou; h.elan = 0; h.cap = cap; Jouer(ref h, Tirage(h.hasard, 6) < 0.5f ? Mouvement.Mort1 : Mouvement.Mort2, 1e3f); h.fondu = 1; tous[k] = h;
        }
        // Un homme n'est plus là : il avait fui avant qu'on arrive.
        public void Oublier(int i)
        {
            var t = troupes[i]; if (t.debout <= 0) return; int k = ordre[premiers[i] + t.debout - 1]; t.debout--; troupes[i] = t; var h = tous[k]; h.place = -1; h.etat = EtatDHomme.Absent; h.presence = 0; tous[k] = h;
        }

        static void Jouer(ref Homme h, Mouvement g, float depuis) { h.avant = h.geste; h.tempsAvant = h.temps; h.fondu = 0; h.geste = (byte)g; h.temps = depuis; }

        public (int debout, int tombes, int partis) Compter(int i)
        {
            int d = 0, m = 0, f = 0; for (int k = premiers[i]; k < premiers[i] + Effectif(i); k++) switch (tous[k].etat) { case EtatDHomme.EnRang: d++; break; case EtatDHomme.Tombe: m++; break; default: f++; break; } return (d, m, f);
        }

        // ---------- Le temps ----------

        // Avance tous les hommes de `duree` secondes de bataille, par petits pas : à grande vitesse, un homme ne traverse pas son voisin.
        public void Avancer(float duree)
        {
            Traits.Clear(); if (duree <= 0 || tous.Length == 0) return; int n = math.clamp((int)math.ceil(duree / SOUS_PAS), 1, SOUS_PAS_AU_PLUS); var fil = default(JobHandle);
            for (int k = 0; k < n; k++)
            {
                fil = new Reperer { tous = tous, troupes = troupes, voisins = voisins }.Schedule(tous.Length, 512, fil);
                fil = new Quadriller { voisins = voisins, tetes = tetes, suivants = suivants, coin = coin, cases = cases }.Schedule(fil);
                fil = new Mouvoir { dt = duree / n, avant = tous, apres = autres, troupes = troupes, gestes = gestes, voisins = voisins, tetes = tetes, suivants = suivants, coin = coin, cases = cases, tires = tires.AsParallelWriter(), chemins = chemins }.Schedule(tous.Length, 64, fil);
                (tous, autres) = (autres, tous);
            }
            fil.Complete(); while (tires.TryDequeue(out var t)) Traits.Add(t.homme); Traits.Sort();
        }

        [BurstCompile]
        struct Reperer : IJobParallelFor
        {
            [ReadOnly] public NativeArray<Homme> tous; [ReadOnly] public NativeArray<TroupeEnMarche> troupes; [WriteOnly] public NativeArray<Voisin> voisins;
            public void Execute(int i) { var h = tous[i]; voisins[i] = new Voisin { ou = h.ou, camp = (short)troupes[h.troupe].camp, monte = h.corps >= Soldats.PREMIER_A_CHEVAL, debout = h.etat == EtatDHomme.EnRang || h.etat == EtatDHomme.Fuyard }; }
        }

        // La grille des voisins : par case, le dernier rangé, et de chacun à celui d'avant.
        [BurstCompile]
        struct Quadriller : IJob
        {
            [ReadOnly] public NativeArray<Voisin> voisins; public NativeArray<int> tetes, suivants; public float2 coin; public int2 cases;
            public unsafe void Execute()
            {
                UnsafeUtility.MemSet(tetes.GetUnsafePtr(), 0xff, (long)tetes.Length * sizeof(int));
                for (int i = 0; i < voisins.Length; i++) { if (!voisins[i].debout) { suivants[i] = -1; continue; } int2 c = math.clamp((int2)((voisins[i].ou - coin) / CASE), 0, cases - 1); int k = c.y * cases.x + c.x; suivants[i] = tetes[k]; tetes[k] = i; }
            }
        }

        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Mouvoir : IJobParallelFor
        {
            const float A_PORTEE = 1.35f, A_PORTEE_A_CHEVAL = 1.9f, CHERCHER = 3.4f, CHERCHER_A_CHEVAL = 4.6f, SORTIR_DES_RANGS = 2.4f;
            public float dt; [ReadOnly] public NativeArray<Homme> avant; [WriteOnly] public NativeArray<Homme> apres; [ReadOnly] public NativeArray<TroupeEnMarche> troupes; [ReadOnly] public NativeArray<GesteCuit> gestes; [ReadOnly] public NativeArray<Voisin> voisins;
            [ReadOnly] public NativeArray<int> tetes, suivants; public float2 coin; public int2 cases; public NativeQueue<TraitTire>.ParallelWriter tires; [ReadOnly] public NativeArray<float2> chemins;

            // Sa place au monde, à son écart près : une ligne d'hommes n'est jamais tirée au cordeau.
            public static float2 Tenir(in Homme h, in TroupeEnMarche t, NativeArray<float2> chemins)
            {
                float2 local = Rangs.Place(math.max(0, h.place), math.max(1, t.debout), t.files, t.espacement, t.ecart) + (new float2(Tirage(h.hasard, 1), Tirage(h.hasard, 2)) - 0.5f) * 2 * t.desordre;
                return t.bornes > 1 ? CheminDeTroupe.Placer(chemins, t.chemin, t.bornes, local.y - t.debutDuChemin, local.x) : Rangs.AuMonde(local, t.centre, t.face);
            }

            static float Alea(ref uint tirage) { tirage ^= tirage << 13; tirage ^= tirage >> 17; tirage ^= tirage << 5; return (tirage >> 8) / 16777216f; }
            static float Cap(float2 d) => math.atan2(d.x, d.y);
            static float Ecart(float de, float vers) { float d = vers - de; return d - 2 * math.PI * math.round(d / (2 * math.PI)); }

            public void Execute(int i)
            {
                var h = avant[i]; if (h.etat == EtatDHomme.Absent) { apres[i] = h; return; } var t = troupes[h.troupe]; int rang0 = h.corps * GESTES; bool monte = h.corps >= Soldats.PREMIER_A_CHEVAL; var cuit = gestes[rang0 + h.geste];
                h.fondu = math.min(1, h.fondu + dt / FONDU); h.tempsAvant += dt;
                if (h.etat == EtatDHomme.Tombe) { h.temps += dt; h.elan *= math.exp(-dt * (monte ? 1.6f : 3.5f)); h.ou += h.elan * dt; apres[i] = h; return; }

                bool fuit = h.etat == EtatDHomme.Fuyard || t.attitude == Attitude.Deroute || t.attitude == Attitude.Partie; float allure = math.length(t.elan), max; float2 vise, avec = 0;
                if (h.etat == EtatDHomme.Fuyard) { float de = (Tirage(h.hasard, 7) - 0.5f) * 0.9f; math.sincos(de, out float s, out float c); vise = h.ou + 30 * new float2(t.arriere.x * c - t.arriere.y * s, t.arriere.x * s + t.arriere.y * c); }
                else { var u = t; if (fuit) { u.desordre = 3.2f; u.espacement *= 1.5f; u.ecart *= 1.8f; } vise = Tenir(h, u, chemins); avec = t.elan; }
                float2 vers = vise - h.ou; float d = math.length(vers);
                max = monte ? math.max(2.6f, allure * 1.35f + 0.8f) : math.max(1.5f, allure * 1.35f + 0.5f); if (d > 7) max = math.max(max, monte ? 7f : 3.1f); if (fuit) max = (monte ? 7.4f : 3.3f) * (0.85f + 0.3f * Tirage(h.hasard, 3));

                // Ses voisins : il s'écarte d'eux tous, et repère le plus proche des ennemis.
                int ennemi = -1; float pres = monte ? CHERCHER_A_CHEVAL : CHERCHER; float2 pousse = 0, versLui = 0; bool luiMonte = false; int2 ici = math.clamp((int2)((h.ou - coin) / CASE), 0, cases - 1); int autour = t.engagee ? monte ? 3 : 2 : 1;
                for (int y = math.max(0, ici.y - autour); y <= math.min(cases.y - 1, ici.y + autour); y++)
                    for (int x = math.max(0, ici.x - autour); x <= math.min(cases.x - 1, ici.x + autour); x++)
                        for (int j = tetes[y * cases.x + x]; j >= 0; j = suivants[j])
                        {
                            if (j == i) continue; var o = voisins[j]; float2 e = h.ou - o.ou; float l = math.length(e); bool lui = o.camp != t.camp; float place = lui ? monte || o.monte ? 1.5f : 0.95f : monte && o.monte ? 1.15f : monte || o.monte ? 0.95f : 0.5f;
                            if (l < place) pousse += (l > 0.02f ? e / l : new float2(Tirage(h.hasard, 4) - 0.5f, Tirage(h.hasard, 5) - 0.5f)) * (1 - l / place); if (lui && l < pres) { pres = l; ennemi = j; versLui = -e / math.max(l, 0.01f); luiMonte = o.monte; }
                        }
                if (fuit) ennemi = -1; float portee = monte || luiMonte ? A_PORTEE_A_CHEVAL : A_PORTEE; bool auContact = ennemi >= 0 && pres < portee + 0.75f; h.adversaire = ennemi;
                if (ennemi >= 0)
                {
                    // Il sort des rangs de quelques pas pour se mettre à portée, pas davantage.
                    float2 pose = h.ou + versLui * (pres - portee), loin = pose - vise; float l = math.length(loin); if (l > SORTIR_DES_RANGS) pose = vise + loin * (SORTIR_DES_RANGS / l); vers = pose - h.ou; d = math.length(vers); avec *= 0.3f; max = math.max(max, monte ? 3.5f : 2.2f);
                }
                else if (t.attitude == Attitude.Melee && !fuit && h.place < 2 * t.files) { vers += t.face * 0.9f; d = math.length(vers); }

                float2 v = avec + vers / 0.7f; float vif = math.length(v); if (vif > max) v *= max / vif; if (math.lengthsq(avec) < 0.01f && d < (ennemi >= 0 ? 0.3f : 0.22f)) v = 0; float force = math.length(pousse); if (force > 0) v += pousse / force * math.min(force * 3, 1.6f);
                float2 dv = v - h.elan; float a = (monte ? 4.5f : 5) * dt, n = math.length(dv); h.elan += n > a ? dv * (a / n) : dv; h.ou += h.elan * dt; vif = math.length(h.elan);

                float vouluCap = auContact || ennemi >= 0 && vif < 1 ? Cap(versLui) : vif > 0.45f && (fuit || math.dot(h.elan, t.face) > -0.25f * vif || d > 4) ? Cap(h.elan) : fuit ? h.cap : Cap(t.bornes > 1 ? CheminDeTroupe.Sens(chemins, t.chemin, t.bornes, Rangs.Place(math.max(0, h.place), math.max(1, t.debout), t.files, t.espacement, t.ecart).y - t.debutDuChemin, t.face) : t.face) + (Tirage(h.hasard, 8) - 0.5f) * 0.3f;
                float ecart = Ecart(h.cap, vouluCap), tour = (monte ? 2.4f : 6.5f) * dt; h.cap += math.clamp(ecart * (1 - math.exp(-dt * 9)), -tour, tour);

                // Son geste. Un coup ou un tir commencé va à son terme, sauf s'il doit courir.
                var g = (Mouvement)h.geste; bool fini = !cuit.boucle && h.temps >= cuit.duree, occupe = !cuit.boucle && !fini && vif < 1.4f && !fuit; h.attente -= dt; var voulu = g;
                if (!occupe)
                {
                    if (fuit) voulu = vif > 0.5f ? Mouvement.Fuite : Mouvement.Pret;
                    else if (vif > (monte ? 3.6f : 1.7f) && t.attitude == Attitude.Charge && t.distance < (monte ? 170 : 60)) voulu = Mouvement.Charge;
                    else if (vif > (monte ? 0.7f : 0.38f)) voulu = monte ? vif > 4.4f ? Mouvement.Course : vif > 1.9f ? Mouvement.Trot : Mouvement.Marche : vif > 2.1f ? Mouvement.Course : Mouvement.Marche;
                    else if (auContact) { if (h.attente <= 0) { float r = Alea(ref h.tirage); voulu = r < 0.48f ? Mouvement.Frappe : r < 0.74f ? Mouvement.Frappe2 : Mouvement.Pare; h.attente = gestes[rang0 + (int)voulu].duree + 0.25f + 1.5f * Alea(ref h.tirage); } else voulu = Mouvement.Pret; }
                    else if (t.attitude == Attitude.Tir && t.tireurs && !monte)
                    {
                        // Tirer, recharger, viser de nouveau : chacun à son moment, à la cadence que le monde compte.
                        if (g == Mouvement.Tire) voulu = Mouvement.Recharge; else if (g == Mouvement.Recharge && !fini) voulu = g; else if (h.attente <= 0) { voulu = Mouvement.Tire; float cycle = gestes[rang0 + (int)Mouvement.Tire].duree + gestes[rang0 + (int)Mouvement.Recharge].duree; h.attente = cycle + math.max(0.3f, UN_TRAIT_TOUTES_LES_S - cycle) * (0.4f + 1.2f * Alea(ref h.tirage)); } else voulu = Mouvement.Pret;
                    }
                    else if (t.victoire && t.distance > 40) voulu = Tirage(h.hasard, 11) < 0.7f ? Mouvement.Joie : Mouvement.Garde; else voulu = t.distance < 150 || t.engagee ? Mouvement.Pret : Mouvement.Garde;
                    if (voulu != g || fini) { var nouveau = gestes[rang0 + (int)voulu]; Jouer(ref h, voulu, nouveau.boucle ? Alea(ref h.tirage) * nouveau.duree : 0); cuit = nouveau; g = voulu; }
                }
                bool deplace = g >= Mouvement.Marche && g <= Mouvement.Fuite; float rythme = deplace ? math.clamp(vif / cuit.vitesse, 0.55f, 1.7f) : 0.92f + 0.16f * Tirage(h.hasard, 10); if (deplace && !fuit) { math.sincos(h.cap, out float s, out float c); if (h.elan.x * s + h.elan.y * c < -0.1f) rythme = -rythme; }
                float suite = h.temps + dt * rythme; if (g == Mouvement.Tire && t.attitude == Attitude.Tir && h.temps < cuit.instant * cuit.duree && suite >= cuit.instant * cuit.duree) tires.Enqueue(new TraitTire { homme = i }); h.temps = suite;

                // Celui qui fuit s'efface au bord du champ, ou quand sa troupe l'a quitté.
                if (t.attitude == Attitude.Partie || h.etat == EtatDHomme.Fuyard && math.any(h.ou < coin + 170 | h.ou > coin + (float2)cases * CASE - 170) || t.attitude == Attitude.Retiree) { h.presence -= dt / 6; if (h.presence <= 0) { h.presence = 0; h.etat = h.etat == EtatDHomme.EnRang ? h.etat : EtatDHomme.Absent; } }
                apres[i] = h;
            }
        }
        const float UN_TRAIT_TOUTES_LES_S = 11; // `[tir] cadence_par_s` de data/bataille.toml : 0,09 trait par homme et par seconde
    }

    // La file d'une troupe dans les rues : elle épouse son chemin au lieu de couper les coins. Les points vont de la queue à la tête.
    public static class CheminDeTroupe
    {
        public const int POINTS = 32;
        // À `s` mètres du premier point, et `cote` mètres à droite du chemin.
        public static float2 Placer(NativeArray<float2> points, int debut, int nombre, float s, float cote)
        {
            float2 sens = Suivre(points, debut, nombre, s, out float2 p); return p + Rangs.Droite(sens) * cote;
        }
        public static float2 Sens(NativeArray<float2> points, int debut, int nombre, float s, float2 sinon) { float2 d = Suivre(points, debut, nombre, s, out _); return math.lengthsq(d) > 0.5f ? d : sinon; }
        static float2 Suivre(NativeArray<float2> points, int debut, int nombre, float s, out float2 ou)
        {
            float2 sens = new float2(0, 1); for (int k = 0; k + 1 < nombre; k++)
            {
                float2 a = points[debut + k], e = points[debut + k + 1] - a; float l = math.length(e); if (l < 1e-3f) continue; sens = e / l; if (s <= l || k + 2 == nombre) { ou = a + sens * s; return sens; } s -= l;
            }
            ou = points[debut] + sens * s; return sens;
        }
    }
}
