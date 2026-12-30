using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Text;
using UnityEngine;

namespace Forge.Interface
{
    // Un meuble des écus : un lion, une aigle, un château… tracé dans une boîte de 100 de large sur 120 de haut, x vers la droite, y vers le bas.
    internal sealed class Meuble
    {
        // Ce que sa case couvre de la boîte, et la distance qu'elle porte au plus de chaque côté de son bord.
        const float GAUCHE = -15, HAUT = -5, LARGE = 130; internal const float PORTEE = 12;
        // Autant de directions où l'on note son point le plus lointain : ce qui les contient toutes contient le meuble.
        const int DIRECTIONS = 32;
        readonly byte[] plans; readonly int debut, cote; readonly float parUnite;
        // Les bouts de sa boîte, et ses points les plus lointains, dans la même mesure.
        internal readonly float X0, Y0, X1, Y1; internal readonly Vector2[] Contour = new Vector2[DIRECTIONS];
        // Vrai si sa boîte est celle de l'écu entier : il se pose alors d'un bord à l'autre du champ.
        internal bool DePleinChamp => X0 == 0 && Y0 == 0 && X1 == 100 && Y1 == 120;
        internal float Largeur => X1 - X0; internal float Hauteur => Y1 - Y0;

        internal Meuble(byte[] plans, int debut, int cote, float x0, float y0, float x1, float y1)
        {
            this.plans = plans; this.debut = debut; this.cote = cote; parUnite = cote / LARGE; X0 = x0; Y0 = y0; X1 = x1; Y1 = y1;
            var loin = new float[DIRECTIONS]; for (int k = 0; k < DIRECTIONS; k++) loin[k] = float.MinValue;
            for (int j = 0; j < cote; j += 2) for (int i = 0; i < cote; i += 2) if (plans[debut + j * cote + i] > 128) for (int k = 0; k < DIRECTIONS; k++)
            {
                float a = 2 * Mathf.PI * k / DIRECTIONS, x = GAUCHE + (i + .5f) / parUnite, y = HAUT + (j + .5f) / parUnite, s = x * Mathf.Cos(a) + y * Mathf.Sin(a); if (s > loin[k]) { loin[k] = s; Contour[k] = new Vector2(x, y); }
            }
        }
        // La distance d'un point au bord du meuble, positive dedans, dans la mesure de sa boîte ; l'encre de ses traits, et sa part du second émail, de 0 à 1.
        internal float Distance(float x, float y) => (Lire(0, x, y, 0) - 128) / 127 * PORTEE;
        internal float Encre(float x, float y) => Lire(1, x, y, 0) / 255;
        internal float Second(float x, float y) => Lire(2, x, y, 0) / 255;
        float Lire(int plan, float x, float y, float dehors)
        {
            float u = (x - GAUCHE) * parUnite - .5f, v = (y - HAUT) * parUnite - .5f; int i = (int)Math.Floor(u), j = (int)Math.Floor(v); if (i < 0 || j < 0 || i >= cote - 1 || j >= cote - 1) return dehors;
            int o = debut + (plan * cote + j) * cote + i; u -= i; v -= j; return (plans[o] * (1 - u) + plans[o + 1] * u) * (1 - v) + (plans[o + cote] * (1 - u) + plans[o + cote + 1] * u) * v;
        }

        // --- Le fichier, écrit par `3d/local3d/carte/blasons.py` ------------------------------------------------------------------------------------

        internal const string FICHIER = "Forge/meubles-de-blason";
        static byte[] octets; static readonly Lazy<Dictionary<string, Meuble>> lus = new Lazy<Dictionary<string, Meuble>>(() => Relire(octets));

        // À appeler du fil de l'écran avant `De` : seul lui peut ouvrir une ressource.
        internal static void Charger() { if (octets == null) octets = (Resources.Load<TextAsset>(FICHIER) ?? throw new FileNotFoundException("les meubles des écus manquent : Resources/" + FICHIER)).bytes; }
        internal static Meuble De(string nom) => lus.Value.TryGetValue(nom, out var m) ? m : throw new ArgumentException("meuble sans dessin : " + nom);
        internal static IEnumerable<string> Noms => lus.Value.Keys;

        // « FMB1 », le nombre des meubles et le côté d'une case ; pour chacun son nom et sa boîte ; puis les cases, trois plans chacune, compressées : un octet s'y écrit comme son écart à celui de gauche.
        internal static Dictionary<string, Meuble> Relire(byte[] octets)
        {
            using var flux = new MemoryStream(octets); using var r = new BinaryReader(flux); if (Encoding.ASCII.GetString(r.ReadBytes(4)) != "FMB1") throw new InvalidDataException("ce fichier n'est pas celui des meubles des écus");
            int n = r.ReadInt32(), cote = r.ReadInt32(), parMeuble = 3 * cote * cote; var fiches = new List<(string nom, float x0, float y0, float x1, float y1)>();
            for (int k = 0; k < n; k++) fiches.Add((Encoding.ASCII.GetString(r.ReadBytes(r.ReadByte())), r.ReadSingle(), r.ReadSingle(), r.ReadSingle(), r.ReadSingle()));
            var plans = new byte[n * parMeuble]; using (var d = new DeflateStream(flux, CompressionMode.Decompress)) for (int lu = 0, a; lu < plans.Length; lu += a) if ((a = d.Read(plans, lu, plans.Length - lu)) == 0) throw new EndOfStreamException("le fichier des meubles des écus est coupé");
            for (int o = 0; o < plans.Length; o += cote) for (int i = 1; i < cote; i++) plans[o + i] += plans[o + i - 1];
            var tous = new Dictionary<string, Meuble>(); for (int k = 0; k < n; k++) { var f = fiches[k]; tous[f.nom] = new Meuble(plans, k * parMeuble, cote, f.x0, f.y0, f.x1, f.y1); } return tous;
        }
    }
}
