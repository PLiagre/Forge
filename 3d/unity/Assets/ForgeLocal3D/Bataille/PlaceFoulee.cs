using Forge.Montagne;
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Où l'on a les pieds, dans une place : au sol, sur ce qui mène d'un niveau à l'autre, ou sur un chemin de ronde.
    public enum Niveau : byte { Sol, Rampe, Ronde }
    public enum GenreDeRampe : byte { Escalier, Echelle, Passage }

    // Ce qui mène d'un niveau à l'autre : un escalier contre l'intérieur d'un mur, une échelle que l'assaillant dresse dehors, ou le passage d'un pan au suivant par la tour qui les sépare.
    public struct Rampe
    {
        public const float CRENEAU = 0.88f;                 // d'une échelle, la part de la course où l'on arrive au créneau : le reste l'enjambe
        const float APPUI = 0.7f, SEUIL = 0.95f, RECUL = 0.36f; // où le créneau est, du pied au chemin de ronde ; sa hauteur au-dessus de ce chemin ; à combien d'une échelle se tient qui la monte
        public float2 pied, haut; public float bas, sommet; // ses deux bouts, et leur altitude
        public int ronde, autre;                            // le mur où mène son haut ; d'un passage, celui de son pied, puis celui de son haut
        public GenreDeRampe genre; public float levee;      // de 0, à terre, à 1, dressée : on n'y monte que dressée
        public float Longueur => math.sqrt(math.distancesq(pied, haut) + (sommet - bas) * (sommet - bas));
        // Le créneau où s'appuie une échelle : x, l'altitude, z ; et ce que gagne vers le mur qui la monte, par mètre de haut.
        public float3 Creneau { get { float2 p = math.lerp(pied, haut, APPUI); return new float3(p.x, sommet + SEUIL, p.y); } }
        public float2 Penche => (haut - pied) * APPUI / math.max(1, sommet + SEUIL - bas);
        // Où l'on est à cette part de sa course : x, l'altitude, z.
        public float3 Ou(float part)
        {
            part = math.saturate(part); if (genre != GenreDeRampe.Echelle) { float2 p = math.lerp(pied, haut, part); return new float3(p.x, math.lerp(bas, sommet, part), p.y); }
            float2 recul = math.normalizesafe(pied - haut) * RECUL, creneau = math.lerp(pied, haut, APPUI) + recul; if (part < CRENEAU) { float t = part / CRENEAU; float2 p = math.lerp(pied + recul, creneau, t); return new float3(p.x, math.lerp(bas, sommet + SEUIL, t), p.y); }
            float r = (part - CRENEAU) / (1 - CRENEAU); float2 q = math.lerp(creneau, haut, r); return new float3(q.x, math.lerp(sommet + SEUIL, sommet, r * r), q.y);
        }
    }

    // Un chemin de ronde : de `debut` à `fin` mètres de `a`, entre le parapet et le vide, et ce qui en part.
    public struct Ronde
    {
        public const float PARAPET = 0.66f, BORD = 1.62f, MAILLE = 0.5f; // ce qu'on y a de large, depuis la face du mur ; d'une altitude relevée à la suivante
        public float2 a, sens, dedans; public float debut, fin; public int premiere, nombre, escalier, escaliers, avant, suivant; // ses altitudes ; ses escaliers ; les passages vers ses deux voisins, −1 sinon
        public bool perce, cede; public float milieu, breche; // percé : on n'y passe plus à moins de `breche` mètres de son milieu ; il va céder : on en court
        public float2 Ou(float s, float z) => a + sens * s + dedans * z;
        public float2 Vers(float2 p) => new float2(math.dot(p - a, sens), math.dot(p - a, dedans));
    }

    // Ce qui lève le sol sous les pieds : l'éboulis d'une brèche, ou le tablier d'un pont.
    public struct Bosse { public float2 milieu, sens, demi; public float niveau; public bool eboulis; }

    // Ce qui se dresse sur un morceau de sol, lu par la distance qui sépare chaque case du plus proche obstacle.
    public struct Ecarts
    {
        public const float MAILLE = 0.5f, PORTEE = 3; // le côté d'une case ; au-delà, un obstacle ne compte plus
        [ReadOnly] public NativeArray<float> distances; public float2 coin; public int2 cases;

        public static Ecarts Vides() => new Ecarts { distances = new NativeArray<float>(1, Allocator.Persistent) };
        // De `bas` à `haut` mètres ; rien n'y est encore mesuré.
        public static Ecarts Entre(float2 bas, float2 haut) { var n = (int2)math.ceil((haut - bas) / MAILLE); return new Ecarts { coin = bas, cases = n, distances = new NativeArray<float>(n.x * n.y, Allocator.Persistent, NativeArrayOptions.UninitializedMemory) }; }
        // Autour de ces obstacles, et rien qu'autour d'eux.
        public static Ecarts Autour(Emprise[] dresses)
        {
            if (dresses.Length == 0) return Vides(); float2 bas = float.MaxValue, haut = float.MinValue; foreach (var e in dresses) { e.Bords(out float2 b, out float2 h); bas = math.min(bas, b); haut = math.max(haut, h); }
            var q = Entre(bas - PORTEE - 1, haut + PORTEE + 1); Etendre.Sur(q, dresses, 0, q.cases); return q;
        }
        public void Rendre() { if (distances.IsCreated) distances.Dispose(); }

        // Jusqu'à ce qui arrête un homme, en mètres : négatif dedans, PORTEE quand rien n'est près ; et vers où l'on s'en écarte.
        public float Loin(float2 p, out float2 dehors)
        {
            dehors = 0; float2 g = (p - coin) / MAILLE - 0.5f; if (math.any(g < 0) || math.any(g >= cases - 1)) return PORTEE; int2 i = (int2)g; float2 f = g - i; int k = i.y * cases.x + i.x; float a = distances[k], b = distances[k + 1], c = distances[k + cases.x], d = distances[k + cases.x + 1];
            dehors = math.normalizesafe(new float2(math.lerp(b - a, d - c, f.y), math.lerp(c - a, d - b, f.x))); return math.lerp(math.lerp(a, b, f.x), math.lerp(c, d, f.x), f.y);
        }
    }

    // Ce qu'une place met sous les pieds des hommes et en travers de leur chemin, tel que leur calcul le lit. En rase campagne, elle est vide.
    public struct PlaceFoulee
    {
        const float PASSE = 0.4f, AU_RAS = 0.55f, VOIT = 3.6f, AU_PAS = 2; // ce qu'il faut de libre de part et d'autre de soi ; à combien d'une tente on la longe ; jusqu'où l'on cherche une allée, et l'allure qu'on y a
        public bool presente; public Ecarts ville, camp; // dans les murs et à leur pied ; chez l'assiégeant, ses tentes, ses chariots et ses machines
        [ReadOnly] public NativeArray<Ronde> rondes; [ReadOnly] public NativeArray<float> altitudes; [ReadOnly] public NativeArray<Rampe> rampes; [ReadOnly] public NativeArray<Bosse> bosses; public int nombreDeRampes, nombreDeBosses; public bool ferme; // ferme : le dernier pan rejoint le premier

        // Une rase campagne : rien n'y arrête personne.
        public static PlaceFoulee Vide() => new PlaceFoulee { ville = Ecarts.Vides(), camp = Ecarts.Vides(), rondes = new NativeArray<Ronde>(1, Allocator.Persistent), altitudes = new NativeArray<float>(1, Allocator.Persistent), rampes = new NativeArray<Rampe>(1, Allocator.Persistent), bosses = new NativeArray<Bosse>(1, Allocator.Persistent) };
        public void Rendre() { ville.Rendre(); camp.Rendre(); if (rondes.IsCreated) rondes.Dispose(); if (altitudes.IsCreated) altitudes.Dispose(); if (rampes.IsCreated) rampes.Dispose(); if (bosses.IsCreated) bosses.Dispose(); }

        // Jusqu'au plus proche de ce qui arrête un homme, dans la ville ou dans le camp, et vers où l'on s'en écarte.
        public float Loin(float2 p, out float2 dehors) { float a = ville.Loin(p, out dehors), b = camp.Loin(p, out var d); if (b >= a) return a; dehors = d; return b; }

        // Où aller quand une tente est sur le chemin : par la première allée qui s'ouvre devant soi ; sans elle, on longe la toile du côté où l'on va déjà, sinon du plus court, sinon chacun du
        // sien. `main` : de quelle main on la tient, 0 quand rien ne gêne ; on n'en change pas, ce qui sort d'un recoin. Dans la ville, on suit les rues.
        public float2 Contourner(ref sbyte main, float2 p, float2 allure, float2 elan, uint hasard)
        {
            sbyte tenue = main; main = 0; float vite = math.length(allure); if (camp.cases.x == 0 || vite < 0.05f) return allure; float loin = camp.Loin(p, out float2 dehors), passe = math.min(PASSE, loin - 0.02f); if (loin >= Ecarts.PORTEE || math.all(dehors == 0)) return allure;
            float2 sens = allure / vite; if (Libre(p, sens, math.min(VOIT, 0.4f + 1.2f * vite), passe)) return allure; float pas = math.min(vite, AU_PAS);
            for (int k = 2; k < 14; k++) { math.sincos((k / 2) * ((k & 1) == 0 ? 0.26f : -0.26f), out float s, out float c); var vers = new float2(sens.x * c - sens.y * s, sens.x * s + sens.y * c); if (math.dot(vers, dehors) < -0.3f && Libre(p, vers, VOIT, passe)) return vers * pas; }
            float2 toile = new float2(-dehors.y, dehors.x); main = tenue; if (main == 0) { float va = math.dot(elan, toile); if (math.abs(va) < 0.3f) va = math.dot(sens, toile) * 1.5f; if (math.abs(va) < 0.3f) va = (hasard & 1) == 0 ? 1 : -1; main = (sbyte)(va > 0 ? 1 : -1); } return math.normalize(toile * main - dehors * math.clamp((loin - AU_RAS) / 0.8f, -1, 1)) * pas;
        }
        // Rien n'arrête qui va dans cette direction sur tant de mètres, à `passe` mètres de part et d'autre.
        bool Libre(float2 p, float2 sens, float jusque, float passe) { for (float t = 0.25f; t < jusque;) { float d = camp.Loin(p + sens * t, out _) - passe; if (d < 0) return false; t += math.max(d, 0.2f); } return true; }

        // Ce que l'éboulis ou le pont ajoute au sol d'ici.
        public float Lever(float2 p, in Relief relief)
        {
            float h = 0; for (int k = 0; k < nombreDeBosses; k++)
            {
                var b = bosses[k]; float2 d = p - b.milieu, q = new float2(math.dot(d, b.sens), math.dot(d, new float2(-b.sens.y, b.sens.x))); if (math.any(math.abs(q) > b.demi)) continue; h = math.max(h, b.eboulis ? Remparts.Hauteur(q.x, q.y) : b.niveau - relief.Lire(p).x);
            }
            return h;
        }

        // L'altitude d'un chemin de ronde à `s` mètres du début de son pan.
        public float Chemin(in Ronde r, float s)
        {
            float x = math.clamp((s - r.debut) / Ronde.MAILLE, 0, r.nombre - 1.001f); int i = (int)x; return math.lerp(altitudes[r.premiere + i], altitudes[r.premiere + math.min(i + 1, r.nombre - 1)], x - i);
        }

        // De ce pan à cet autre par les murs : combien de pans à passer, négatif dans l'autre sens.
        public int Tour(int de, int a) { int n = rondes.Length, d = a - de; if (ferme) { if (d > n / 2) d -= n; else if (d < -n / 2) d += n; } return d; }
    }

    // Mesure, autour de chaque obstacle, la distance qui en sépare une case. `bas`, `haut` : les cases à refaire.
    [BurstCompile(FloatMode = FloatMode.Fast)]
    struct Etendre : IJob
    {
        [ReadOnly] public NativeArray<Emprise> obstacles; public NativeArray<float> distances; public float2 coin; public int2 cases, bas, haut;
        public static void Sur(in Ecarts ou, Emprise[] dresses, int2 bas, int2 haut) { using (var liste = new NativeArray<Emprise>(dresses, Allocator.TempJob)) new Etendre { obstacles = liste, distances = ou.distances, coin = ou.coin, cases = ou.cases, bas = bas, haut = haut }.Run(); }
        public void Execute()
        {
            for (int y = bas.y; y < haut.y; y++) for (int x = bas.x; x < haut.x; x++) distances[y * cases.x + x] = Ecarts.PORTEE;
            for (int k = 0; k < obstacles.Length; k++)
            {
                var e = obstacles[k]; e.Bords(out float2 b, out float2 h); int2 de = math.max(bas, (int2)math.floor((b - Ecarts.PORTEE - coin) / Ecarts.MAILLE)), a = math.min(haut, (int2)math.ceil((h + Ecarts.PORTEE - coin) / Ecarts.MAILLE));
                for (int y = de.y; y < a.y; y++) for (int x = de.x; x < a.x; x++) { int c = y * cases.x + x; distances[c] = math.min(distances[c], e.Distance(coin + (new float2(x, y) + 0.5f) * Ecarts.MAILLE)); }
            }
        }
    }
}
