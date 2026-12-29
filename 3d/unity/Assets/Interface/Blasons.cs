using System;
using System.Collections.Generic;
using System.Globalization;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // Les écus des pays, dessinés d'après les armes servies (`/armes`) : la forme de l'écu, sa partition, puis ses pièces l'une sur l'autre. Un pays dont on ignore
    // les armes a un écu uni, à la couleur que la carte lui donne. Rien n'y vient d'une image.
    // Un écu se compte en largeurs : il va de 0 à 1 de gauche à droite, et de 0 à `PROPORTION` de haut en bas.
    public static class Blasons
    {
        public const float PROPORTION = 1.2f; public const int LARGEUR = 120, HAUTEUR = 144;
        const int PAR_TEXEL = 3; const float CERNE = .022f, ORLE = .062f;
        static readonly Dictionary<EcuLu, Texture2D> peints = new Dictionary<EcuLu, Texture2D>(); static readonly Dictionary<Color32, Texture2D> unis = new Dictionary<Color32, Texture2D>();

        // L'écu d'un pays ; `couleur` : celle que la carte donne au pays, pour l'écu uni.
        public static Texture2D De(ArmesLues armes, string pays, Color couleur) => armes?.De(pays) is ArmesDUnPays siennes ? De(siennes.Ecu) : Uni(couleur);
        public static Texture2D De(EcuLu ecu) => peints.TryGetValue(ecu, out var t) && t != null ? t : peints[ecu] = Tirer(ecu.Partition, Peindre(ecu));
        public static Texture2D Uni(Color couleur) { Color32 cle = couleur; cle.a = 255; return unis.TryGetValue(cle, out var t) && t != null ? t : unis[cle] = Tirer("uni", Peindre((x, y, bord) => cle)); }
        static Texture2D Tirer(string nom, Color32[] pixels)
        {
            var t = new Texture2D(LARGEUR, HAUTEUR, TextureFormat.RGBA32, true) { name = "Écu, " + nom, wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Trilinear, hideFlags = HideFlags.DontSave }; t.SetPixels32(pixels); t.Apply(true, true); return t;
        }

        // --- L'écu --------------------------------------------------------------------------------------------------------------------------------

        // Les pixels d'un écu, rang du bas d'abord.
        public static Color32[] Peindre(EcuLu ecu) => Peindre((x, y, bord) => Champ(ecu, x, y, PROPORTION, bord));

        // La distance d'un point au bord de l'écu, nulle ou négative dehors : le haut droit, les flancs droits, puis deux arcs aussi larges que l'écu, qui se joignent en pointe.
        static float AuBord(float x, float y)
        {
            float epaule = PROPORTION - Mathf.Sqrt(.75f), flanc = y <= epaule ? Mathf.Min(x, 1 - x) : Mathf.Min(1 - Mathf.Sqrt(x * x + (y - epaule) * (y - epaule)), 1 - Mathf.Sqrt((1 - x) * (1 - x) + (y - epaule) * (y - epaule))); return Mathf.Min(flanc, y);
        }
        static Color32[] Peindre(Func<float, float, float, Color> champ)
        {
            var pixels = new Color32[LARGEUR * HAUTEUR]; const float n = PAR_TEXEL * PAR_TEXEL;
            for (int j = 0; j < HAUTEUR; j++) for (int i = 0; i < LARGEUR; i++)
            {
                float r = 0, v = 0, b = 0, couvre = 0;
                for (int k = 0; k < PAR_TEXEL * PAR_TEXEL; k++)
                {
                    float x = (i + (k % PAR_TEXEL + .5f) / PAR_TEXEL) / LARGEUR, y = (j + (k / PAR_TEXEL + .5f) / PAR_TEXEL) / LARGEUR, bord = AuBord(x, y); if (bord <= 0) continue; Color c;
                    if (bord < CERNE) c = MatieresCabinet.CerneDeLEcu; else if (bord < ORLE) c = MatieresCabinet.OrleDeLEcu(y / PROPORTION);
                    // Le champ est peint sur un bois un peu bombé : plus clair en haut, plus sombre vers la pointe et le long de l'orle.
                    else { c = champ(x, y, bord); float jour = Mathf.Lerp(1.10f, .84f, y / PROPORTION) * Mathf.Lerp(.78f, 1, Mathf.Clamp01((bord - ORLE) / .05f)); c.r *= jour; c.g *= jour; c.b *= jour; }
                    r += c.r; v += c.g; b += c.b; couvre++;
                }
                // Le vide garde la teinte du cerne : l'écu réduit n'a pas de halo.
                var fin = couvre > 0 ? new Color(r / couvre, v / couvre, b / couvre, couvre / n) : MatieresCabinet.CerneDeLEcu; if (couvre == 0) fin.a = 0; pixels[(HAUTEUR - 1 - j) * LARGEUR + i] = fin;
            }
            return pixels;
        }

        // --- Ses partitions et ses pièces ----------------------------------------------------------------------------------------------------------

        // La couleur d'un champ large de 1 et haut de `h`, en ce point ; `bord` : ce qui le sépare du bord du champ ou de l'écu.
        static Color Champ(EcuLu e, float x, float y, float h, float bord)
        {
            if (e.Partition == EcuLu.ECARTELE)
            {
                const float COUPE = .52f; bool droite = x >= .5f, bas = y >= COUPE; float haut = (bas ? PROPORTION - COUPE : COUPE) * 2, u = (droite ? x - .5f : x) * 2, v = (bas ? y - COUPE : y) * 2;
                return Champ(e.Quartiers[droite != bas ? 1 : 0], u, v, haut, Mathf.Min(Mathf.Min(u, 1 - u), Mathf.Min(Mathf.Min(v, haut - v), bord * 2)));
            }
            Color c = MatieresCabinet.Email(e.Emaux[0]);
            if (e.Partition == EcuLu.POINTS_EQUIPOLES) c = MatieresCabinet.Email(e.Emaux[(Mathf.Min(2, (int)(x * 3)) + Mathf.Min(2, (int)(y * 3 / h))) % 2]);
            else if (e.Partition == EcuLu.BANDE) c = MatieresCabinet.Email(e.Emaux[Mathf.Clamp((int)((y - x + 1) / (h + 1) * Mathf.Max(2, e.Nombre)), 0, 63) % 2]);
            foreach (var p in e.Pieces) if (Porte(p, x, y, h, bord) is int email) c = MatieresCabinet.Email(p.Emaux[email]); return c;
        }
        // L'émail de la pièce en ce point, par son rang ; nul là où elle n'est pas.
        static int? Porte(PieceDArmes p, float x, float y, float h, float bord)
        {
            const float BRAS = .115f, LARGE = .13f, MILIEU = .47f;
            switch (p.Nature)
            {
                case EcuLu.CROIX: return Mathf.Abs(x - .5f) < BRAS || Mathf.Abs(y - h * MILIEU) < BRAS ? 0 : (int?)null;
                case EcuLu.CHEF: return y < h * .33f ? 0 : (int?)null;
                // Une bordure de deux émaux est componée : ses compons se suivent le long du bord.
                case EcuLu.BORDURE: return bord >= LARGE ? (int?)null : p.Emaux.Count == 1 ? 0 : ((int)((y < LARGE || y > h - LARGE ? x : y) * 5) + (x > .5f ? 1 : 0)) % 2;
                case EcuLu.FLEUR_DE_LIS: return Meubles(Lis, p.Nombre, x, y, h) ? 0 : (int?)null;
                // Un semis se coupe au bord du champ, comme une étoffe.
                case EcuLu.SEMIS_DE_FLEURS_DE_LIS: { const float PAS = .29f, RANG = .27f; int rang = Mathf.FloorToInt(y / RANG); float dx = Mathf.Repeat(x + (rang % 2) * PAS / 2 - .5f + PAS / 2, PAS) - PAS / 2; return Lis.En(dx, y - (rang + .5f) * RANG, .20f) ? 0 : (int?)null; }
            }
            throw new ArgumentException("pièce inconnue : " + p.Nature);
        }
        // Un meuble seul au milieu, deux et un quand il y en a trois, en lignes au-delà.
        static bool Meubles(Meuble m, int nombre, float x, float y, float h)
        {
            if (nombre == 1) return m.En(x - .5f, y - h * .47f, .66f); if (nombre == 2) return m.En(x - .5f, y - h * .27f, .40f) || m.En(x - .5f, y - h * .66f, .40f);
            if (nombre == 3) return m.En(x - .275f, y - h * .28f, .35f) || m.En(x - .725f, y - h * .28f, .35f) || m.En(x - .5f, y - h * .66f, .35f);
            int colonnes = Mathf.CeilToInt(Mathf.Sqrt(nombre)), lignes = (nombre + colonnes - 1) / colonnes; float cote = 1f / (colonnes + .5f); for (int k = 0; k < nombre; k++) if (m.En(x - (k % colonnes + .75f) * cote, y - (k / colonnes + .75f) * h / (lignes + .5f), cote * .9f)) return true; return false;
        }

        // --- Les meubles : des formes tracées à la plume ----------------------------------------------------------------------------------------------

        static readonly Lazy<Meuble> lis = new Lazy<Meuble>(() => new Meuble(true, "M50 2 C58 13 67 25 67 40 C67 53 60 62 57 75 L50 75 Z M60 75 C61 58 68 38 84 31 C97 26 108 38 103 52 C100 61 90 65 83 60 C89 57 91 50 85 47 C76 43 69 60 67 75 Z M30 76 L70 76 L70 84 L30 84 Z M50 85 L57 85 C56 97 54 109 50 120 Z M60 85 L68 85 C69 95 77 101 86 101 C77 110 62 105 60 85 Z"));
        static Meuble Lis => lis.Value;

        // Une forme pleine, donnée par des tracés fermés (M, L, C, Z) dans une boîte de 100 de large ; `miroir` y ajoute son reflet autour du milieu.
        internal sealed class Meuble
        {
            const int FIN = 256; const float GAUCHE = -10, HAUT = -4, COTE = 130; // la part du dessin que la grille couvre
            readonly bool[] plein = new bool[FIN * FIN]; readonly Vector2 milieu;
            internal Meuble(bool miroir, string trace)
            {
                float bas = float.MaxValue, haut = float.MinValue; foreach (var contour in Tracer(trace)) { Emplir(contour); foreach (var p in contour) { bas = Mathf.Min(bas, p.y); haut = Mathf.Max(haut, p.y); } if (!miroir) continue; for (int k = 0; k < contour.Count; k++) contour[k] = new Vector2(100 - contour[k].x, contour[k].y); Emplir(contour); }
                milieu = new Vector2(50, (bas + haut) / 2);
            }
            // La forme, large de `cote`, couvre-t-elle ce point compté depuis son milieu ?
            internal bool En(float dx, float dy, float cote)
            {
                int i = Mathf.FloorToInt((dx / cote * 100 + milieu.x - GAUCHE) / COTE * FIN), j = Mathf.FloorToInt((dy / cote * 100 + milieu.y - HAUT) / COTE * FIN); return i >= 0 && i < FIN && j >= 0 && j < FIN && plein[j * FIN + i];
            }
            void Emplir(List<Vector2> contour)
            {
                var croises = new List<float>();
                for (int j = 0; j < FIN; j++)
                {
                    float y = HAUT + (j + .5f) / FIN * COTE; croises.Clear(); for (int a = contour.Count - 1, b = 0; b < contour.Count; a = b++) { Vector2 p = contour[a], q = contour[b]; if (p.y <= y != q.y <= y) croises.Add(p.x + (y - p.y) / (q.y - p.y) * (q.x - p.x)); } croises.Sort();
                    for (int k = 0; k + 1 < croises.Count; k += 2) { int de = Mathf.Max(0, Mathf.CeilToInt((croises[k] - GAUCHE) / COTE * FIN - .5f)), a = Mathf.Min(FIN - 1, Mathf.FloorToInt((croises[k + 1] - GAUCHE) / COTE * FIN - .5f)); for (int i = de; i <= a; i++) plein[j * FIN + i] = true; }
                }
            }
            static List<List<Vector2>> Tracer(string trace)
            {
                var contours = new List<List<Vector2>>(); List<Vector2> contour = null; string[] mots = trace.Replace("M", " M ").Replace("L", " L ").Replace("C", " C ").Replace("Z", " Z ").Split(new[] { ' ', ',' }, StringSplitOptions.RemoveEmptyEntries); int k = 0; char geste = ' ';
                float N() => float.Parse(mots[k++], CultureInfo.InvariantCulture); Vector2 P() { float x = N(); return new Vector2(x, N()); }
                while (k < mots.Length)
                {
                    if (char.IsLetter(mots[k][0])) { geste = mots[k++][0]; if (geste == 'Z') { contours.Add(contour); contour = null; continue; } }
                    if (geste == 'M') { contour = new List<Vector2> { P() }; geste = 'L'; continue; } if (geste == 'L') { contour.Add(P()); continue; }
                    Vector2 a = contour[contour.Count - 1], b = P(), c = P(), d = P(); const int PAS = 12; for (int s = 1; s <= PAS; s++) { float t = s / (float)PAS, u = 1 - t; contour.Add(u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d); }
                }
                return contours;
            }
        }
    }
}
