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

    // Ce qu'une place met sous les pieds des hommes et en travers de leur chemin, tel que leur calcul le lit. En rase campagne, elle est vide.
    public struct PlaceFoulee
    {
        public const float MAILLE = 0.5f, PORTEE = 3; // le côté d'une case ; au-delà, un obstacle ne compte plus
        public bool presente; [ReadOnly] public NativeArray<float> distances; public float2 coin; public int2 cases;
        [ReadOnly] public NativeArray<Ronde> rondes; [ReadOnly] public NativeArray<float> altitudes; [ReadOnly] public NativeArray<Rampe> rampes; [ReadOnly] public NativeArray<Bosse> bosses; public int nombreDeRampes, nombreDeBosses; public bool ferme; // ferme : le dernier pan rejoint le premier

        // Une rase campagne : rien n'y arrête personne.
        public static PlaceFoulee Vide() => new PlaceFoulee { distances = new NativeArray<float>(1, Allocator.Persistent), rondes = new NativeArray<Ronde>(1, Allocator.Persistent), altitudes = new NativeArray<float>(1, Allocator.Persistent), rampes = new NativeArray<Rampe>(1, Allocator.Persistent), bosses = new NativeArray<Bosse>(1, Allocator.Persistent) };
        public void Rendre() { if (distances.IsCreated) distances.Dispose(); if (rondes.IsCreated) rondes.Dispose(); if (altitudes.IsCreated) altitudes.Dispose(); if (rampes.IsCreated) rampes.Dispose(); if (bosses.IsCreated) bosses.Dispose(); }

        // Jusqu'à ce qui arrête un homme, en mètres : négatif dedans, PORTEE quand rien n'est près ; et vers où l'on s'en écarte.
        public float Loin(float2 p, out float2 dehors)
        {
            dehors = 0; float2 g = (p - coin) / MAILLE - 0.5f; if (math.any(g < 0) || math.any(g >= cases - 1)) return PORTEE; int2 i = (int2)g; float2 f = g - i; int k = i.y * cases.x + i.x; float a = distances[k], b = distances[k + 1], c = distances[k + cases.x], d = distances[k + cases.x + 1];
            dehors = math.normalizesafe(new float2(math.lerp(b - a, d - c, f.y), math.lerp(c - a, d - b, f.x))); return math.lerp(math.lerp(a, b, f.x), math.lerp(c, d, f.x), f.y);
        }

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
        public void Execute()
        {
            for (int y = bas.y; y < haut.y; y++) for (int x = bas.x; x < haut.x; x++) distances[y * cases.x + x] = PlaceFoulee.PORTEE;
            for (int k = 0; k < obstacles.Length; k++)
            {
                var e = obstacles[k]; e.Bords(out float2 b, out float2 h); int2 de = math.max(bas, (int2)math.floor((b - PlaceFoulee.PORTEE - coin) / PlaceFoulee.MAILLE)), a = math.min(haut, (int2)math.ceil((h + PlaceFoulee.PORTEE - coin) / PlaceFoulee.MAILLE));
                for (int y = de.y; y < a.y; y++) for (int x = de.x; x < a.x; x++) { int c = y * cases.x + x; distances[c] = math.min(distances[c], e.Distance(coin + (new float2(x, y) + 0.5f) * PlaceFoulee.MAILLE)); }
            }
        }
    }
}
