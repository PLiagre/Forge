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
        public float2 ou, elan, penche; public float cap, hauteur; // en mètres et en m/s ; de combien il penche, par mètre de haut ; son cap en radians, 0 vers le nord ; ce qui le lève au-dessus du sol, sur un mur ou une échelle
        public Niveau niveau; public sbyte sens; public short appui; public float avancee; // dans une place : où il a les pieds, le mur ou la rampe qui le porte, et où il en est de cette rampe, qu'il monte (+1) ou descend (−1) ; au sol, la main dont il longe une tente
        public int troupe, place;                           // sa troupe ; sa place dans ses rangs, tant qu'il en tient une
        public EtatDHomme etat; public byte corps, geste, avant;
        public float temps, tempsAvant, fondu;              // l'instant de son geste, celui du geste qu'il quitte, la part du nouveau
        public float attente, presence, depuis;             // avant son prochain coup ; de 1 à 0 quand il quitte le champ ; depuis combien de temps il est dans cet état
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

    // Comment une troupe se range : en bloc, en file dans une rue, le long d'un chemin de ronde, au pied de ses échelles, autour d'un bélier, serrée dans une brèche ou dans une porte.
    public enum Disposition : byte { Bloc, File, Mur, Echelles, Belier, Passage }

    // Une troupe telle que ses hommes la voient à cette image.
    public struct TroupeEnMarche
    {
        public int camp, debout, files; public float espacement, ecart;
        public float2 centre, face, elan, arriere;          // `arriere` : vers où ses fuyards s'en vont
        public Attitude attitude; public LieuDeTroupe lieu; public bool engagee, tireurs, montee, victoire;
        public float distance;                              // jusqu'à l'ennemi le plus proche, bord à bord
        public float desordre;                              // ce que chacun s'écarte de sa place, en mètres
        public int chemin, bornes; public float debutDuChemin, allure; // dans une rue, sa file suit un chemin : ses points, la distance du premier à son milieu, et la vitesse où elle le suit

        // Devant une place, et dedans.
        public Disposition disposition; public bool dedans; public int ordre;   // `dedans` : elle est dans les murs ; `ordre` change quand ses rangs se refont
        public int pan, echelles, premiere; public float passes; // le pan qu'elle tient ou qu'elle escalade ; ses échelles, la première d'entre elles, et combien d'hommes ont passé
        public int franchi, dressees;                       // le pan par-dessus lequel elle entre ou est entrée, −1 sinon, et les échelles qu'elle y a dressées
        public int grimpe;                                  // le mur que sa tête prend par ses escaliers, −1 sinon
        public float2 engin, vers; public int pousseurs;    // le milieu de son bélier, où il va, et combien le poussent ; dans un passage, le milieu de la ligne où l'on se joint, et vers où est l'ennemi
    }

    // Un trait qui part : qui l'a tiré.
    public struct TraitTire { public int homme; }

    // Tous les hommes d'une bataille. Chacun court après sa place dans sa troupe, s'écarte de ses voisins, va au contact de l'ennemi qui
    // est à sa portée et joue le geste de ce qu'il fait. Ce qui est décidé vient du monde : combien d'une troupe tombent ou fuient, et
    // quand. Ici, on choisit seulement lesquels.
    public sealed partial class HommesDeBataille : IDisposable
    {
        public const float CASE = 2, SOUS_PAS = 0.05f, FONDU = 0.2f;
        public const int GESTES = (int)Mouvement.Mort2 + 1; const int SOUS_PAS_AU_PLUS = 6; // autant que la table de `Soldats`

        public NativeArray<Homme> Tous => tous; public int Nombre => tous.Length; public int Debout(int troupe) => troupes[troupe].debout;
        public NativeArray<TroupeEnMarche> Troupes => troupes;
        public int Premier(int troupe) => premiers[troupe];
        public int Homme(int troupe, int place) => ordre[premiers[troupe] + place]; // qui tient cette place
        public int Un(int troupe, float alea) { int n = troupes[troupe].debout; return n == 0 ? -1 : Homme(troupe, math.min(n - 1, (int)(alea * n))); } // l'un de ceux qui sont debout, −1 s'il n'en reste pas
        public readonly List<int> Traits = new List<int>();                          // ceux qui ont tiré à la dernière image

        NativeArray<Homme> tous, autres; NativeArray<TroupeEnMarche> troupes; NativeArray<GesteCuit> gestes; NativeArray<int> tetes, suivants; NativeArray<Voisin> voisins; NativeQueue<TraitTire> tires; NativeArray<float3> chemins, postes; PlaceFoulee place, vide; Relief relief, plat;
        readonly int[] ordre, premiers; readonly float2[] dernieresFaces; readonly float2 coin; readonly int2 cases;

        // Ce que ses voisins lisent d'un homme.
        struct Voisin { public float2 ou; public float pied, avancee; public short camp, rampe; public sbyte sens; public bool monte, debout; }

        // `corpsDe(troupe, rang)` : le corps de l'homme de ce rang d'arrivée dans sa troupe.
        public HommesDeBataille(BatailleLue b, GesteCuit[] table, Func<int, int, int> corpsDe, uint graine = 1)
        {
            int n = 0; premiers = new int[b.Troupes.Length]; for (int i = 0; i < b.Troupes.Length; i++) { premiers[i] = n; n += b.Troupes[i].HommesAuDepart; }
            tous = new NativeArray<Homme>(n, Allocator.Persistent); autres = new NativeArray<Homme>(n, Allocator.Persistent, NativeArrayOptions.UninitializedMemory); troupes = new NativeArray<TroupeEnMarche>(b.Troupes.Length, Allocator.Persistent); gestes = new NativeArray<GesteCuit>(table, Allocator.Persistent);
            suivants = new NativeArray<int>(n, Allocator.Persistent); voisins = new NativeArray<Voisin>(n, Allocator.Persistent); tires = new NativeQueue<TraitTire>(Allocator.Persistent); chemins = new NativeArray<float3>(math.max(1, b.Troupes.Length) * CheminDeTroupe.POINTS, Allocator.Persistent); postes = new NativeArray<float3>(math.max(1, n), Allocator.Persistent);
            plat = relief = new Relief { hauteurs = new NativeArray<float>(4, Allocator.Persistent), maille = 1e5f, cote = 2 }; vide = place = PlaceFoulee.Vide();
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
            if (tous.IsCreated) tous.Dispose(); if (autres.IsCreated) autres.Dispose(); if (troupes.IsCreated) troupes.Dispose(); if (gestes.IsCreated) gestes.Dispose(); if (tetes.IsCreated) tetes.Dispose(); if (suivants.IsCreated) suivants.Dispose(); if (voisins.IsCreated) voisins.Dispose(); if (tires.IsCreated) tires.Dispose(); if (chemins.IsCreated) chemins.Dispose(); if (postes.IsCreated) postes.Dispose(); if (plat.hauteurs.IsCreated) plat.hauteurs.Dispose(); vide.Rendre();
        }

        // La place où ils se battent, telle qu'elle est à cette image, et le sol qu'elle a.
        public void Fouler(in PlaceFoulee place, in Relief relief) { this.place = place; this.relief = relief; }

        // Un nombre de 0 à 1 qui est à cet homme, le même à chaque fois.
        public static float Tirage(uint hasard, uint rang) => (math.hash(new uint2(hasard, rang)) >> 8) / 16777216f;

        // ---------- Les rangs ----------

        // Met la troupe dans l'état du film. Ses rangs se refont quand ses files changent, qu'elle a tourné d'un quart de tour ou qu'elle se range autrement.
        public void Mettre(int i, in TroupeEnMarche voulue)
        {
            var t = voulue; var avant = troupes[i]; t.debout = avant.debout; t.files = math.max(1, math.min(voulue.files, math.max(1, t.debout))); bool refaire = avant.files > 0 && t.files != math.max(1, math.min(avant.files, math.max(1, t.debout))) || avant.files > 0 && t.disposition == Disposition.Bloc && math.dot(dernieresFaces[i], t.face) < 0.2f || avant.files > 0 && (t.disposition != avant.disposition || t.ordre != avant.ordre || t.pan != avant.pan && t.disposition != Disposition.File);
            troupes[i] = t; if (refaire || avant.files == 0) dernieresFaces[i] = t.face; if (refaire) Ranger(i);
        }

        // Pose d'un coup toute la troupe à ses places : au premier instant, ou quand on entre au milieu d'une bataille.
        public void Placer(int i, in TroupeEnMarche t, int debout)
        {
            var u = t; u.debout = debout; u.files = math.max(1, math.min(t.files, math.max(1, debout))); troupes[i] = u; dernieresFaces[i] = u.face;
            for (int p = 0; p < debout; p++)
            {
                int k = ordre[premiers[i] + p]; var h = tous[k]; h.place = p; h.elan = 0; h.etat = EtatDHomme.EnRang; var b = Viser(h, u, place, chemins, postes); h.ou = b.ou; h.cap = b.cap; h.niveau = b.niveau; h.appui = (short)b.appui; h.avancee = b.avancee; h.sens = 0; Asseoir(ref h, place, relief); tous[k] = h;
            }
        }

        void Ranger(int i)
        {
            var t = troupes[i]; int d = i * CheminDeTroupe.POINTS;
            if (t.disposition == Disposition.File && t.bornes > 1) Rangs.Ranger(ordre, premiers[i], t.debout, t.files, h => CheminDeTroupe.Vers(chemins, d, t.bornes, tous[h].ou), 0, new float2(0, 1));
            else if (t.disposition == Disposition.Mur) { var r = place.rondes[t.pan]; Rangs.Etaler(ordre, premiers[i], t.debout, t.files, h => -r.Vers(tous[h].ou).x); }
            else if (t.disposition == Disposition.Passage) Rangs.Ranger(ordre, premiers[i], t.debout, t.files, h => Postes.Devant(tous[h].ou - t.engin, t.vers), 0, new float2(0, 1));
            else Rangs.Ranger(ordre, premiers[i], t.debout, t.files, h => tous[h].ou, t.centre, t.face); Numeroter(i, 0);
        }
        void Numeroter(int i, int depuis) { for (int p = depuis; p < troupes[i].debout; p++) { int k = ordre[premiers[i] + p]; var h = tous[k]; if (h.place != p) { h.place = p; tous[k] = h; } } }

        // Le chemin que suit la file d'une troupe dans les rues, de sa queue à sa tête, et ce qu'on a de place de part et d'autre de chacun de ses points.
        public void Tracer(int i, float3[] points, int nombre) { for (int k = 0; k < math.min(nombre, CheminDeTroupe.POINTS); k++) chemins[i * CheminDeTroupe.POINTS + k] = points[k]; }

        // Les places qu'une troupe prend de part et d'autre de cette ligne, pour qui regarde vers `vers`. Rend combien se tiennent de front, et à combien de la ligne est le dernier.
        public (int front, float fond) Poster(int i, in Ecarts sol, float2 ligne, float2 vers, float demi, float entre, float ecart) { int premier = premiers[i], front = Postes.Ranger(sol, ligne, vers, demi, entre, ecart, Effectif(i), (k, p) => postes[premier + k] = p, out float fond); return (front, fond); }

        // Un homme quitte les rangs : il tombe, ou il s'enfuit. Ceux de derrière avancent. Rend son rang dans la bataille, −1 s'il n'en reste pas.
        public int Perdre(int i, bool tombe, float alea)
        {
            var t = troupes[i]; if (t.debout <= 0) return -1; int place = Choisir(i, tombe, alea), k = ordre[premiers[i] + place];
            t.debout = Rangs.Fermer(ordre, premiers[i], t.debout, t.files, place); t.files = math.max(1, math.min(t.files, math.max(1, t.debout))); troupes[i] = t; Numeroter(i, place);
            var h = tous[k]; h.place = -1; h.depuis = 0; h.etat = tombe ? EtatDHomme.Tombe : EtatDHomme.Fuyard; if (tombe) Jouer(ref h, Tirage(h.hasard, 6) < (h.adversaire >= 0 ? 0.35f : 0.6f) ? Mouvement.Mort1 : Mouvement.Mort2, 0); tous[k] = h; return k;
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
                var h = tous[k]; if (h.etat != EtatDHomme.Fuyard && !(h.etat == EtatDHomme.Absent && h.presence < 1)) continue; if (h.etat == EtatDHomme.Absent) { h.ou = t.centre - t.face * 12; h.niveau = Niveau.Sol; } h.etat = EtatDHomme.EnRang; h.depuis = 0; h.presence = 1; h.place = t.debout; ordre[premiers[i] + t.debout] = k; t.debout++; tous[k] = h; troupes[i] = t; return true;
            }
            return false;
        }
        int Effectif(int i) => (i + 1 < premiers.Length ? premiers[i + 1] : tous.Length) - premiers[i];

        // Pose un mort où il est tombé avant qu'on arrive.
        public void Gesir(int i, float2 ou, float cap, int ronde = -1)
        {
            var t = troupes[i]; if (t.debout <= 0) return; int k = ordre[premiers[i] + t.debout - 1]; t.debout--; troupes[i] = t; var h = tous[k]; h.place = -1; h.etat = EtatDHomme.Tombe; h.ou = ou; h.elan = 0; h.cap = cap; h.niveau = ronde >= 0 ? Niveau.Ronde : Niveau.Sol; h.appui = (short)ronde; Asseoir(ref h, place, relief); Jouer(ref h, Tirage(h.hasard, 6) < 0.5f ? Mouvement.Mort1 : Mouvement.Mort2, 1e3f); h.fondu = 1; tous[k] = h;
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
                fil = new Reperer { tous = tous, troupes = troupes, voisins = voisins, relief = relief, dansUnePlace = place.presente }.Schedule(tous.Length, 512, fil);
                fil = new Quadriller { voisins = voisins, tetes = tetes, suivants = suivants, coin = coin, cases = cases }.Schedule(fil);
                fil = new Mouvoir { dt = duree / n, avant = tous, apres = autres, troupes = troupes, gestes = gestes, voisins = voisins, tetes = tetes, suivants = suivants, coin = coin, cases = cases, tires = tires.AsParallelWriter(), chemins = chemins, postes = postes, place = place, relief = relief }.Schedule(tous.Length, 64, fil);
                (tous, autres) = (autres, tous);
            }
            fil.Complete(); while (tires.TryDequeue(out var t)) Traits.Add(t.homme); Traits.Sort();
        }

        [BurstCompile]
        struct Reperer : IJobParallelFor
        {
            [ReadOnly] public NativeArray<Homme> tous; [ReadOnly] public NativeArray<TroupeEnMarche> troupes; [WriteOnly] public NativeArray<Voisin> voisins; [ReadOnly] public Relief relief; public bool dansUnePlace;
            public void Execute(int i) { var h = tous[i]; voisins[i] = new Voisin { ou = h.ou, pied = dansUnePlace ? relief.Lire(h.ou).x + h.hauteur : 0, camp = (short)troupes[h.troupe].camp, rampe = h.niveau == Niveau.Rampe ? h.appui : (short)-1, avancee = h.avancee, sens = h.sens, monte = h.corps >= Soldats.PREMIER_A_CHEVAL, debout = h.etat == EtatDHomme.EnRang || h.etat == EtatDHomme.Fuyard }; }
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
        partial struct Mouvoir : IJobParallelFor
        {
            const float A_PORTEE = 1.35f, A_PORTEE_A_CHEVAL = 1.9f, CHERCHER = 3.4f, CHERCHER_A_CHEVAL = 4.6f, SORTIR_DES_RANGS = 2.4f;
            public float dt; [ReadOnly] public NativeArray<Homme> avant; [WriteOnly] public NativeArray<Homme> apres; [ReadOnly] public NativeArray<TroupeEnMarche> troupes; [ReadOnly] public NativeArray<GesteCuit> gestes; [ReadOnly] public NativeArray<Voisin> voisins;
            [ReadOnly] public NativeArray<int> tetes, suivants; public float2 coin; public int2 cases; public NativeQueue<TraitTire>.ParallelWriter tires; [ReadOnly] public NativeArray<float3> chemins, postes; [ReadOnly] public PlaceFoulee place; [ReadOnly] public Relief relief;

            static float Alea(ref uint tirage) { tirage ^= tirage << 13; tirage ^= tirage >> 17; tirage ^= tirage << 5; return (tirage >> 8) / 16777216f; }
            static float Ecart(float de, float vers) { float d = vers - de; return d - 2 * math.PI * math.round(d / (2 * math.PI)); }

            public void Execute(int i)
            {
                var h = avant[i]; if (h.etat == EtatDHomme.Absent) { apres[i] = h; return; } var t = troupes[h.troupe]; int rang0 = h.corps * GESTES; bool monte = h.corps >= Soldats.PREMIER_A_CHEVAL; var cuit = gestes[rang0 + h.geste];
                h.fondu = math.min(1, h.fondu + dt / FONDU); h.tempsAvant += dt; h.depuis += dt;
                if (h.etat == EtatDHomme.Tombe) { h.temps += dt; h.elan *= math.exp(-dt * (monte ? 1.6f : 3.5f)); h.ou += h.elan * dt; if (place.presente) Choir(ref h); apres[i] = h; return; }

                bool fuit = h.etat == EtatDHomme.Fuyard || t.attitude == Attitude.Deroute || t.attitude == Attitude.Partie; float allure = t.disposition == Disposition.File ? t.allure : math.length(t.elan), max; But but;
                if (h.etat == EtatDHomme.Fuyard) but = Fuir(h, t); else { var u = t; if (fuit && !t.dedans) { u.desordre = 3.2f; u.espacement *= 1.5f; u.ecart *= 1.8f; } but = Viser(h, u, place, chemins, postes); }
                var va = Aller(h, t, but); float2 vise = va.vise, avec = va.avec, vers = vise - h.ou; float d = math.max(math.length(vers), va.reste), monteeLibre = va.rampe >= 0 ? place.rampes[va.rampe].Longueur : 0, libre = 1e3f, pied = place.presente ? relief.Lire(h.ou).x + h.hauteur : 0; bool surUneRampe = h.niveau == Niveau.Rampe;
                max = monte ? math.max(2.6f, allure * 1.35f + 0.8f) : math.max(1.5f, allure * 1.35f + 0.5f); if (d > 7) max = math.max(max, monte ? 7f : 3.1f); if (fuit) max = (monte ? 7.4f : 3.3f) * (0.85f + 0.3f * Tirage(h.hasard, 3)); bool cede = h.niveau == Niveau.Ronde && place.rondes[h.appui].cede && d > 0.5f; if (cede) max = EN_COURANT;

                // Ses voisins : il s'écarte d'eux tous, et repère le plus proche des ennemis.
                int ennemi = -1; float pres = monte ? CHERCHER_A_CHEVAL : CHERCHER; float2 pousse = 0, versLui = 0; bool luiMonte = false; int2 ici = math.clamp((int2)((h.ou - coin) / CASE), 0, cases - 1); int autour = t.engagee ? monte ? 3 : 2 : 1;
                for (int y = math.max(0, ici.y - autour); y <= math.min(cases.y - 1, ici.y + autour); y++)
                    for (int x = math.max(0, ici.x - autour); x <= math.min(cases.x - 1, ici.x + autour); x++)
                        for (int j = tetes[y * cases.x + x]; j >= 0; j = suivants[j])
                        {
                            if (j == i) continue; var o = voisins[j];
                            if (va.rampe >= 0 && o.rampe == va.rampe && (va.echelle || o.sens == va.sens))
                            {
                                // Sur une échelle ou un escalier, on suit celui de devant ; on n'y met le pied que s'il a laissé la place.
                                float devant = (o.avancee - (surUneRampe ? h.avancee : va.bout)) * monteeLibre * va.sens; if (surUneRampe ? devant > 0.02f || devant > -0.02f && j > i : math.abs(devant) < 1.1f) libre = math.min(libre, math.max(0, devant));
                            }
                            if (math.abs(o.pied - pied) > 1.6f) continue; float2 e = h.ou - o.ou; float l = math.length(e); bool lui = o.camp != t.camp; float place = lui ? monte || o.monte ? 1.5f : 0.95f : monte && o.monte ? 1.15f : monte || o.monte ? 0.95f : 0.5f;
                            if (l < place) pousse += (l > 0.02f ? e / l : new float2(Tirage(h.hasard, 4) - 0.5f, Tirage(h.hasard, 5) - 0.5f)) * (1 - l / place); if (lui && l < pres) { pres = l; ennemi = j; versLui = -e / math.max(l, 0.01f); luiMonte = o.monte; }
                        }
                if (fuit) ennemi = -1; float portee = monte || luiMonte ? A_PORTEE_A_CHEVAL : A_PORTEE; bool auContact = ennemi >= 0 && pres < portee + 0.75f; h.adversaire = ennemi;
                if (ennemi >= 0)
                {
                    // Il sort des rangs de quelques pas pour se mettre à portée, pas davantage.
                    float2 pose = h.ou + versLui * (pres - portee), loin = pose - (place.presente && d > 4 ? h.ou : vise); float l = math.length(loin); if (l > SORTIR_DES_RANGS) pose = vise + loin * (SORTIR_DES_RANGS / l); vers = pose - h.ou; d = math.length(vers); avec *= 0.3f; max = math.max(max, monte ? 3.5f : 2.2f);
                }
                else if (t.attitude == Attitude.Melee && !fuit && h.place < 2 * t.files && t.disposition <= Disposition.File) { vers += (t.disposition == Disposition.File ? va.sensDeLaRue : t.face) * 0.9f; d = math.length(vers); }

                float2 v = avec + vers / 0.7f; float vif = math.length(v); if (vif > max) v *= max / vif; if (math.lengthsq(avec) < 0.01f && d < (ennemi >= 0 ? 0.3f : 0.22f)) v = 0; if (h.niveau == Niveau.Sol) v = place.Contourner(ref h.sens, h.ou, v, h.elan, h.hasard); float force = math.length(pousse); if (force > 0) v += pousse / force * math.min(force * 3, 1.6f);
                if (surUneRampe) vif = Gravir(ref h, va, libre, fuit);
                else
                {
                    float2 dv = v - h.elan; float a = (monte ? 4.5f : cede ? 12 : 5) * dt, n = math.length(dv); h.elan += n > a ? dv * (a / n) : dv; h.ou += h.elan * dt; vif = math.length(h.elan); if (place.presente) Fouler(ref h, va, libre);
                }
                if (place.presente) h.penche += (Pencher(h) - h.penche) * (1 - math.exp(-dt * 7));

                math.sincos(but.cap, out float faceX, out float faceY); bool surUneEchelle = surUneRampe && va.echelle;
                float vouluCap = surUneRampe && !auContact ? va.cap : auContact || ennemi >= 0 && vif < 1 ? Cap(versLui) : vif > 0.45f && (fuit || h.elan.x * faceX + h.elan.y * faceY > -0.25f * vif || d > 4) ? Cap(h.elan) : fuit ? h.cap : but.cap + (Tirage(h.hasard, 8) - 0.5f) * 0.3f;
                float ecart = Ecart(h.cap, vouluCap), tour = (monte ? 2.4f : 6.5f) * dt; h.cap += math.clamp(ecart * (1 - math.exp(-dt * 9)), -tour, tour);

                // Son geste. Un coup ou un tir commencé va à son terme, sauf s'il doit courir.
                var g = (Mouvement)h.geste; bool fini = !cuit.boucle && h.temps >= cuit.duree, occupe = !cuit.boucle && !fini && vif < 1.4f && !fuit; h.attente -= dt; var voulu = g;
                if (!occupe)
                {
                    if (surUneEchelle && !(auContact && vif < 0.1f)) voulu = Mouvement.Grimpe;
                    else if (t.disposition == Disposition.Belier && h.place < t.pousseurs && h.place >= 0 && d < 0.8f && !fuit) voulu = Mouvement.Pousse;
                    else if (fuit) voulu = vif > 0.5f ? Mouvement.Fuite : Mouvement.Pret;
                    else if (vif > (monte ? 3.6f : 1.7f) && t.attitude == Attitude.Charge && t.distance < (monte ? 170 : 60)) voulu = Mouvement.Charge;
                    else if (vif > (monte ? 0.7f : 0.38f)) voulu = monte ? vif > 4.4f ? Mouvement.Course : vif > 1.9f ? Mouvement.Trot : Mouvement.Marche : vif > 2.1f ? Mouvement.Course : Mouvement.Marche;
                    else if (auContact) { if (h.attente <= 0) { float r = Alea(ref h.tirage); voulu = r < 0.48f ? Mouvement.Frappe : r < 0.74f ? Mouvement.Frappe2 : Mouvement.Pare; h.attente = gestes[rang0 + (int)voulu].duree + 0.25f + 1.5f * Alea(ref h.tirage); } else voulu = Mouvement.Pret; }
                    else if (t.attitude == Attitude.Tir && t.tireurs && !monte)
                    {
                        // Tirer, recharger, viser de nouveau : chacun à son moment, à la cadence que le monde compte.
                        if (g == Mouvement.Tire) voulu = Mouvement.Recharge; else if (g == Mouvement.Recharge && !fini) voulu = g; else if (h.attente <= 0) { voulu = Mouvement.Tire; float cycle = gestes[rang0 + (int)Mouvement.Tire].duree + gestes[rang0 + (int)Mouvement.Recharge].duree; h.attente = cycle + math.max(0.3f, UN_TRAIT_TOUTES_LES_S - cycle) * (0.4f + 1.2f * Alea(ref h.tirage)); } else voulu = Mouvement.Vise;
                    }
                    else if (t.victoire && t.distance > 40) voulu = Tirage(h.hasard, 11) < 0.7f ? Mouvement.Joie : Mouvement.Garde; else if (t.disposition == Disposition.Echelles || t.disposition == Disposition.Belier) voulu = Tirage(h.hasard, 12) < 0.85f ? Mouvement.Garde : Mouvement.Pret;
                    else voulu = t.distance < (t.tireurs ? AU_COUTEAU : 150) || t.engagee ? Mouvement.Pret : Mouvement.Garde;
                    if (voulu != g || fini) { var nouveau = gestes[rang0 + (int)voulu]; Jouer(ref h, voulu, nouveau.boucle ? Alea(ref h.tirage) * nouveau.duree : 0); cuit = nouveau; g = voulu; }
                }
                bool deplace = g >= Mouvement.Marche && g <= Mouvement.Fuite; float rythme = deplace ? math.clamp(vif / cuit.vitesse, 0.55f, 1.7f) : 0.92f + 0.16f * Tirage(h.hasard, 10); if (deplace && !fuit) { math.sincos(h.cap, out float s, out float c); if (h.elan.x * s + h.elan.y * c < -0.1f) rythme = -rythme; }
                if (g == Mouvement.Grimpe) rythme = math.min(1.8f, vif / math.max(0.1f, cuit.vitesse)) * (h.sens < 0 ? -1 : 1); else if (g == Mouvement.Pousse && allure > 0.2f) rythme = math.clamp(vif / math.max(0.1f, cuit.vitesse), 0.4f, 1.8f);
                float suite = h.temps + dt * rythme; if (g == Mouvement.Tire && t.attitude == Attitude.Tir && h.temps < cuit.instant * cuit.duree && suite >= cuit.instant * cuit.duree) tires.Enqueue(new TraitTire { homme = i }); h.temps = suite;

                // Celui qui fuit s'efface au bord du champ, ou quand sa troupe l'a quitté ; dans une ville, il se cache dans la première porte venue.
                if (h.etat == EtatDHomme.Fuyard && t.dedans && h.niveau == Niveau.Sol && h.depuis > 4) h.presence -= dt / 2;
                if (t.attitude == Attitude.Partie || h.etat == EtatDHomme.Fuyard && math.any(h.ou < coin + 170 | h.ou > coin + (float2)cases * CASE - 170) || t.attitude == Attitude.Retiree) { h.presence -= dt / 6; if (h.presence <= 0) { h.presence = 0; h.etat = h.etat == EtatDHomme.EnRang ? h.etat : EtatDHomme.Absent; } }
                apres[i] = h;
            }
        }
        const float AU_COUTEAU = 25; // l'ennemi plus près que cela, un tireur passe son arme dans son dos et tire sa lame
        const float UN_TRAIT_TOUTES_LES_S = 11; // `[tir] cadence_par_s` de data/bataille.toml : 0,09 trait par homme et par seconde
    }

    // La file d'une troupe dans les rues : elle épouse son chemin au lieu de couper les coins. Les points vont de la queue à la tête ; chacun dit la place qu'on y a de part et d'autre.
    public static class CheminDeTroupe
    {
        public const int POINTS = 32;
        // À `s` mètres du premier point, et `cote` mètres à droite du chemin, si la rue est assez large.
        public static float2 Placer(NativeArray<float3> points, int debut, int nombre, float s, float cote, out float2 sens) { sens = Suivre(points, debut, nombre, s, out float2 p, out float large); return p + Rangs.Droite(sens) * math.clamp(cote, -large, large); }
        static float2 Suivre(NativeArray<float3> points, int debut, int nombre, float s, out float2 ou, out float large)
        {
            float2 sens = new float2(0, 1); large = 12; for (int k = 0; k + 1 < nombre; k++)
            {
                float2 a = points[debut + k].xy, e = points[debut + k + 1].xy - a; float l = math.length(e); if (l < 1e-3f) continue; sens = e / l; if (s <= l || k + 2 == nombre) { ou = a + sens * s; large = math.lerp(points[debut + k].z, points[debut + k + 1].z, math.saturate(s / l)); return sens; } s -= l;
            }
            ou = points[debut].xy + sens * s; return sens;
        }
        // Où en est de ce chemin quelqu'un qui se tient là : à droite de lui, puis à combien du premier point.
        public static float2 Vers(NativeArray<float3> points, int debut, int nombre, float2 p)
        {
            float mieux = float.MaxValue, fait = 0; float2 la = 0; for (int k = 0; k + 1 < nombre; k++)
            {
                float2 a = points[debut + k].xy, e = points[debut + k + 1].xy - a; float l = math.length(e); if (l < 1e-3f) continue; e /= l; float brut = math.dot(p - a, e), t = math.clamp(brut, k == 0 ? -1e3f : 0, k + 2 == nombre ? 1e3f : l), d = math.distancesq(p, a + e * t); if (d < mieux) { mieux = d; la = new float2(math.dot(p - a, Rangs.Droite(e)), fait + t); } fait += l;
            }
            return la;
        }
        public static float Longueur(NativeArray<float3> points, int debut, int nombre) { float l = 0; for (int k = 0; k + 1 < nombre; k++) l += math.distance(points[debut + k].xy, points[debut + k + 1].xy); return l; }
    }
}
