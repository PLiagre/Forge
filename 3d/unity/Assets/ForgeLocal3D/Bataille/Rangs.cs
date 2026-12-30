using System;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Les places d'une troupe en ordre : des files côte à côte, des rangs l'un derrière l'autre, le dernier rang centré. Une place se
    // compte de gauche à droite puis d'avant en arrière ; sa position, depuis le milieu de la troupe : x vers sa droite, y vers l'avant.
    // `ordre[p]` est l'homme qui tient la place p ; les places tenues vont de 0 à `hommes` − 1, sans trou.
    public static class Rangs
    {
        public static int Nombre(int hommes, int files) => (hommes + files - 1) / files;
        public static int AuRang(int rang, int hommes, int files) => math.clamp(hommes - rang * files, 0, files);

        public static float2 Place(int place, int hommes, int files, float espacement, float ecart)
        {
            int rang = place / files, file = place - rang * files; return new float2((file - (AuRang(rang, hommes, files) - 1) * 0.5f) * espacement, ((Nombre(hommes, files) - 1) * 0.5f - rang) * ecart);
        }

        // La droite d'une troupe qui regarde vers `face`.
        public static float2 Droite(float2 face) => new float2(face.y, -face.x);
        public static float2 AuMonde(float2 local, float2 centre, float2 face) => centre + Droite(face) * local.x + face * local.y;

        // La place `vide` se libère. Chacun derrière elle, dans sa file, avance d'un rang ; le dernier de la troupe prend la place qui reste.
        // Rend le nombre d'hommes encore en rang.
        public static int Fermer(int[] ordre, int debut, int hommes, int files, int vide)
        {
            int p = vide; for (; p + files < hommes; p += files) ordre[debut + p] = ordre[debut + p + files];
            if (p != hommes - 1) ordre[debut + p] = ordre[debut + hommes - 1]; return hommes - 1;
        }

        // Range des hommes d'où qu'ils viennent : les plus avancés au premier rang, et chaque rang de gauche à droite. Une troupe qui
        // s'étire, se resserre ou fait demi-tour ne se croise donc pas. `ou(h)` : où est l'homme h.
        [ThreadStatic] static float[] cles;
        public static void Ranger(int[] ordre, int debut, int hommes, int files, Func<int, float2> ou, float2 centre, float2 face)
        {
            if (hommes <= 1) return; if (cles == null || cles.Length < hommes) cles = new float[math.max(hommes, 256)]; float2 droite = Droite(face);
            for (int k = 0; k < hommes; k++) cles[k] = -math.dot(ou(ordre[debut + k]) - centre, face); Trier(ordre, debut, 0, hommes);
            for (int r = 0; r < hommes; r += files)
            {
                int n = math.min(files, hommes - r); for (int k = 0; k < n; k++) cles[r + k] = math.dot(ou(ordre[debut + r + k]) - centre, droite); Trier(ordre, debut, r, n);
            }
        }
        // Range des hommes le long d'une ligne, de gauche à droite : un devant, un derrière, et ainsi de suite. Sur un chemin de ronde, personne ne se croise.
        public static void Etaler(int[] ordre, int debut, int hommes, int files, Func<int, float> droite)
        {
            if (hommes <= 1) return; if (cles == null || cles.Length < hommes) cles = new float[math.max(hommes, 256)]; for (int k = 0; k < hommes; k++) cles[k] = droite(ordre[debut + k]); Trier(ordre, debut, 0, hommes); int rangs = Nombre(hommes, files); if (rangs == 1) return;
            var suite = new int[hommes]; for (int k = 0; k < hommes; k++) suite[k] = ordre[debut + k]; int pris = 0; for (int f = 0; f < files && pris < hommes; f++) for (int r = 0; r < rangs && pris < hommes; r++) { int p = r * files + f; if (p < hommes) ordre[debut + p] = suite[pris++]; }
        }
        // Trie `n` hommes par leur clé ; à clé égale, par leur rang : deux machines rangent pareil.
        static void Trier(int[] ordre, int debut, int de, int n)
        {
            for (int pas = n / 2; pas > 0; pas = pas == 2 ? 1 : (int)(pas / 2.2f))
                for (int i = pas; i < n; i++)
                {
                    float c = cles[de + i]; int h = ordre[debut + de + i], j = i;
                    for (; j >= pas && (cles[de + j - pas] > c || cles[de + j - pas] == c && ordre[debut + de + j - pas] > h); j -= pas) { cles[de + j] = cles[de + j - pas]; ordre[debut + de + j] = ordre[debut + de + j - pas]; }
                    cles[de + j] = c; ordre[debut + de + j] = h;
                }
        }
    }
}
