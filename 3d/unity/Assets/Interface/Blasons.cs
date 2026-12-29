using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // Les écus des pays, dessinés d'après les armes servies (`/armes`) : la forme de l'écu, sa partition, puis ses pièces l'une sur l'autre. Un pays dont on ignore
    // les armes a un écu uni, à la couleur que la carte lui donne. Les meubles sont les nôtres (`Meuble`) : aucune image n'est lue.
    // Un écu se compte en largeurs : il va de 0 à 1 de gauche à droite, et de 0 à `PROPORTION` de haut en bas.
    public static class Blasons
    {
        public const float PROPORTION = 1.2f; public const int LARGEUR = 120, HAUTEUR = 144;
        const int PAR_TEXEL = 3; const float CERNE = .022f, ORLE = .062f;
        static readonly ConcurrentDictionary<EcuLu, Lazy<Color32[]>> composes = new ConcurrentDictionary<EcuLu, Lazy<Color32[]>>(), tissees = new ConcurrentDictionary<EcuLu, Lazy<Color32[]>>();
        static readonly Dictionary<EcuLu, Texture2D> peints = new Dictionary<EcuLu, Texture2D>(), drapees = new Dictionary<EcuLu, Texture2D>(); static readonly Dictionary<Color32, Texture2D> unis = new Dictionary<Color32, Texture2D>(), uniesDrapees = new Dictionary<Color32, Texture2D>();

        // L'écu d'un pays ; `couleur` : celle que la carte donne au pays, pour l'écu uni.
        public static Texture2D De(ArmesLues armes, string pays, Color couleur) => armes?.De(pays) is ArmesDUnPays siennes ? De(siennes.Ecu) : Uni(couleur);
        public static Texture2D De(EcuLu ecu)
        {
            if (peints.TryGetValue(ecu, out var t) && t != null) return t; Meuble.Charger(); t = Tirer("Écu, " + ecu.Partition, Composer(ecu)); composes.TryRemove(ecu, out _); return peints[ecu] = t;
        }
        // La carte pâlit la couleur d'un pays pour le papier : sur un écu, elle reprend le corps d'un émail.
        public static Texture2D Uni(Color couleur)
        {
            Color32 cle = couleur; cle.a = 255; if (unis.TryGetValue(cle, out var t) && t != null) return t; Color email = Corser(couleur); return unis[cle] = Tirer("Écu, uni", Peindre((x, y) => email));
        }
        static Color Corser(Color couleur) { Color.RGBToHSV(couleur, out float teinte, out float vive, out float claire); return Color.HSVToRGB(teinte, Mathf.Min(.72f, vive * 1.35f), Mathf.Min(.62f, claire * .74f)); }

        // La bannière d'un pays : les mêmes armes sur une étoffe aussi haute que l'écu ; unie si on les ignore.
        public static Texture2D Banniere(ArmesLues armes, string pays, Color couleur)
        {
            if (armes?.De(pays) is ArmesDUnPays siennes)
            {
                EcuLu ecu = siennes.Ecu; if (drapees.TryGetValue(ecu, out var t) && t != null) return t; Meuble.Charger(); t = Tirer("Bannière, " + ecu.Partition, Tisser(ecu)); tissees.TryRemove(ecu, out _); return drapees[ecu] = t;
            }
            Color32 cle = couleur; cle.a = 255; if (uniesDrapees.TryGetValue(cle, out var unie) && unie != null) return unie; Color email = Corser(couleur); return uniesDrapees[cle] = Tirer("Bannière, unie", Draper((x, y) => email));
        }
        // La couleur que portent les gens d'un pays : celle du champ de ses armes, celle de sa première pièce si le champ est de métal ; et si l'une et l'autre
        // manquent, ou sont de sable, celle du champ. D'armes inconnues, celle de son écu uni.
        public static Color Livree(ArmesLues armes, string pays, Color couleur)
        {
            if (!(armes?.De(pays) is ArmesDUnPays siennes)) return Corser(couleur); EcuLu e = siennes.Ecu; while (e.Quartiers.Count > 0) e = e.Quartiers[0];
            return MatieresCabinet.Email(e.Emaux.Concat(e.Pieces.SelectMany(p => p.Emaux)).FirstOrDefault(m => m != "or" && m != "argent" && m != "sable") ?? e.Emaux[0]);
        }
        // Compose à l'avance, hors du fil de l'écran, les écus que la carte montre par dizaines d'un coup, puis les bannières que les armées lèvent en cours de partie. À appeler du fil de l'écran.
        public static Task Preparer(ArmesLues armes)
        {
            if (armes == null) return Task.CompletedTask; Meuble.Charger(); var ecus = armes.Toutes.Select(a => a.Ecu).ToList(); List<EcuLu> aPeindre = ecus.Where(e => !peints.ContainsKey(e)).ToList(), aTisser = ecus.Where(e => !drapees.ContainsKey(e)).ToList();
            var quelques = new ParallelOptions { MaxDegreeOfParallelism = Math.Max(1, Environment.ProcessorCount / 4) }; return Task.Run(() => { Parallel.ForEach(aPeindre, quelques, e => Composer(e)); Parallel.ForEach(aTisser, quelques, e => Tisser(e)); });
        }
        static Color32[] Composer(EcuLu ecu) => composes.GetOrAdd(ecu, e => new Lazy<Color32[]>(() => Peindre(e))).Value;
        static Color32[] Tisser(EcuLu ecu) => tissees.GetOrAdd(ecu, e => new Lazy<Color32[]>(() => Draper(Champ.Etoffe(e).En))).Value;
        static Texture2D Tirer(string nom, Color32[] pixels)
        {
            var t = new Texture2D(LARGEUR, HAUTEUR, TextureFormat.RGBA32, true) { name = nom, wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Trilinear, hideFlags = HideFlags.DontSave }; t.SetPixels32(pixels); t.Apply(true, true); return t;
        }

        // --- L'écu --------------------------------------------------------------------------------------------------------------------------------

        // Les pixels d'un écu, rang du bas d'abord.
        public static Color32[] Peindre(EcuLu ecu) => Peindre(Champ.Entier(ecu).En);

        // La distance d'un point au bord de l'écu, nulle ou négative dehors : le haut droit, les flancs droits, puis deux arcs aussi larges que l'écu, qui se joignent en pointe.
        static float AuBord(float x, float y)
        {
            float epaule = PROPORTION - Mathf.Sqrt(.75f), flanc = y <= epaule ? Mathf.Min(x, 1 - x) : Mathf.Min(1 - Mathf.Sqrt(x * x + (y - epaule) * (y - epaule)), 1 - Mathf.Sqrt((1 - x) * (1 - x) + (y - epaule) * (y - epaule))); return Mathf.Min(flanc, y);
        }
        static Color32[] Peindre(Func<float, float, Color> champ)
        {
            var pixels = new Color32[LARGEUR * HAUTEUR]; const float n = PAR_TEXEL * PAR_TEXEL; Color cerne = MatieresCabinet.CerneDeLEcu;
            for (int j = 0; j < HAUTEUR; j++) for (int i = 0; i < LARGEUR; i++)
            {
                float r = 0, v = 0, b = 0, couvre = 0;
                for (int k = 0; k < PAR_TEXEL * PAR_TEXEL; k++)
                {
                    float x = (i + (k % PAR_TEXEL + .5f) / PAR_TEXEL) / LARGEUR, y = (j + (k / PAR_TEXEL + .5f) / PAR_TEXEL) / LARGEUR, bord = AuBord(x, y); if (bord <= 0) continue; Color c;
                    if (bord < CERNE) c = cerne; else if (bord < ORLE) c = MatieresCabinet.OrleDeLEcu(y / PROPORTION);
                    // Le champ est peint sur un bois un peu bombé : plus clair en haut, plus sombre vers la pointe et le long de l'orle.
                    else { c = champ(x, y); float jour = Mathf.Lerp(1.10f, .86f, y / PROPORTION) * Mathf.Lerp(.74f, 1, Mathf.Clamp01((bord - ORLE) / .045f)); c.r *= jour; c.g *= jour; c.b *= jour; }
                    r += c.r; v += c.g; b += c.b; couvre++;
                }
                // Le vide garde la teinte du cerne : l'écu réduit n'a pas de halo.
                var fin = couvre > 0 ? new Color(r / couvre, v / couvre, b / couvre, couvre / n) : cerne; if (couvre == 0) fin.a = 0; pixels[(HAUTEUR - 1 - j) * LARGEUR + i] = fin;
            }
            return pixels;
        }

        // Les pixels d'une bannière, rang du bas d'abord : son étoffe entière, ourlée d'un trait.
        static Color32[] Draper(Func<float, float, Color> champ)
        {
            var pixels = new Color32[LARGEUR * HAUTEUR]; const float n = PAR_TEXEL * PAR_TEXEL; Color cerne = MatieresCabinet.CerneDeLEcu;
            for (int j = 0; j < HAUTEUR; j++) for (int i = 0; i < LARGEUR; i++)
            {
                float r = 0, v = 0, b = 0;
                for (int k = 0; k < PAR_TEXEL * PAR_TEXEL; k++)
                {
                    float x = (i + (k % PAR_TEXEL + .5f) / PAR_TEXEL) / LARGEUR, y = (j + (k / PAR_TEXEL + .5f) / PAR_TEXEL) / LARGEUR; Color c = AuBordDeLEtoffe(x, y) < CERNE ? cerne : champ(x, y); r += c.r; v += c.g; b += c.b;
                }
                pixels[(HAUTEUR - 1 - j) * LARGEUR + i] = new Color(r / n, v / n, b / n);
            }
            return pixels;
        }
        static float AuBordDeLEtoffe(float x, float y) => Mathf.Min(Mathf.Min(x, 1 - x), Mathf.Min(y, PROPORTION - y));

        // --- Le champ -------------------------------------------------------------------------------------------------------------------------------

        // Un champ large de 1 et haut de `Haut` : l'écu entier, ou l'un de ses quartiers, agrandi. `Fin` : combien de ses largeurs fait l'écu ; un trait y garde
        // l'épaisseur qu'il a ailleurs.
        sealed class Champ
        {
            // Un petit écu sur le tout fait cette part de la largeur du grand, cerné d'un trait.
            const float COUPE = .435f, MILIEU = .47f, LARGEUR_D_UNE_BORDURE = .10f, PETIT = .36f, TRAIT_DU_PETIT = .013f;
            readonly EcuLu e; readonly Champ petit; readonly Champ[] quartiers; readonly Piece[] pieces; readonly Color un, deux; readonly Func<float, float, float> ecu, dedans;
            // `Cadre` : ce que l'orle laisse voir du champ. `Milieu` : la hauteur de son cœur.
            internal readonly float Haut, Fin, Milieu; internal readonly Rect Cadre, Zone;

            internal static Champ Entier(EcuLu e) => new Champ(e, PROPORTION, 1, PROPORTION * MILIEU, Rect.MinMaxRect(ORLE, ORLE, 1 - ORLE, PROPORTION), AuBord, (x, y) => 9);
            // Le même sur une étoffe, jusqu'à son ourlet.
            internal static Champ Etoffe(EcuLu e) => new Champ(e, PROPORTION, 1, PROPORTION * .5f, Rect.MinMaxRect(0, 0, 1, PROPORTION), (x, y) => AuBordDeLEtoffe(x, y) + ORLE, (x, y) => 9);

            // `ecu` : la distance au bord de l'écu ; `dedans` : aux lignes qui séparent ce quartier des autres ; toutes deux dans la mesure du champ.
            Champ(EcuLu e, float haut, float fin, float milieu, Rect cadre, Func<float, float, float> ecu, Func<float, float, float> dedans, Rect? zone = null)
            {
                this.e = e; this.ecu = ecu; this.dedans = dedans; Haut = haut; Fin = fin; Milieu = milieu; Cadre = cadre;
                bool Porte(params string[] natures) => e.Pieces.Any(p => natures.Contains(p.Nature)); float dessus = Porte(EcuLu.CHEF, EcuLu.CHEF_ENDENTE) ? Haut * .33f + .02f : Porte(EcuLu.LAMBEL) ? HautDuLambel + .17f : cadre.yMin;
                Zone = zone ?? Rect.MinMaxRect(cadre.xMin, dessus, cadre.xMax, cadre.yMax); marge = Porte("trescheur") ? .165f : Porte(EcuLu.BORDURE, EcuLu.BORDURE_ENGRELEE) ? LARGEUR_D_UNE_BORDURE + .02f : .03f + .015f * Mathf.Max(0, 2 - fin);
                quartiers = Quartiers().ToArray(); if (e.Emaux.Count > 0) un = MatieresCabinet.Email(e.Emaux[0]); if (e.Emaux.Count > 1) deux = MatieresCabinet.Email(e.Emaux[1]); pieces = e.Pieces.Select(p => new Piece(p, this)).ToArray();
                if (e.SurLeTout != null) petit = new Champ(e.SurLeTout, PROPORTION, Fin / PETIT, PROPORTION * MILIEU, Rect.MinMaxRect(0, 0, 1, PROPORTION), (x, y) => AuBord(x, y) + ORLE * Fin / PETIT, (x, y) => 9);
            }
            readonly float marge;
            internal float HautDuLambel => Cadre.yMin + .085f;
            // Ce qui sépare un point du bord du champ, l'orle ôté ; et ce qui le sépare de ce que les meubles doivent laisser libre.
            internal float Bord(float x, float y) => Mathf.Min(ecu(x, y) - ORLE * Fin, dedans(x, y));
            internal float Libre(float x, float y) => Bord(x, y) - marge;
            internal static float LargeurDUneBordure => LARGEUR_D_UNE_BORDURE;

            IEnumerable<Champ> Quartiers()
            {
                IReadOnlyList<EcuLu> q = e.Quartiers; var c = Cadre; Func<float, float, float> dehors = ecu, autour = dedans;
                if (e.Partition == EcuLu.ECARTELE) for (int k = 0; k < 4; k++)
                {
                    bool d = k % 2 == 1, b = k > 1; float ox = d ? .5f : 0, oy = b ? Haut * COUPE : 0, haut = (b ? Haut * (1 - COUPE) : Haut * COUPE) * 2;
                    yield return new Champ(q[q.Count == 4 ? k : d != b ? 1 : 0], haut, Fin * 2, b ? haut * MILIEU : haut * .5f + c.yMin, Rect.MinMaxRect(d ? 0 : c.xMin * 2, b ? 0 : c.yMin * 2, d ? 1 - (1 - c.xMax) * 2 : 1, haut),
                        (x, y) => dehors(ox + x / 2, oy + y / 2) * 2, (x, y) => Mathf.Min(Mathf.Min(d ? x : 1 - x, b ? y : haut - y), autour(ox + x / 2, oy + y / 2) * 2));
                }
                else if (e.Partition == EcuLu.PARTI) for (int k = 0; k < q.Count; k++)
                {
                    int n = q.Count; float ox = k / (float)n, haut = Haut * n; bool premier = k == 0, dernier = k == n - 1;
                    yield return new Champ(q[k], haut, Fin * n, haut * .45f, Rect.MinMaxRect(premier ? c.xMin * n : 0, c.yMin * n, dernier ? 1 - (1 - c.xMax) * n : 1, haut),
                        (x, y) => dehors(ox + x / n, y / n) * n, (x, y) => Mathf.Min(Mathf.Min(premier ? 9 : x, dernier ? 9 : 1 - x), autour(ox + x / n, y / n) * n));
                }
                else if (e.Partition == EcuLu.COUPE) for (int k = 0; k < 2; k++)
                {
                    bool b = k == 1; float coupe = Haut * MILIEU, oy = b ? coupe : 0, haut = b ? Haut - coupe : coupe;
                    yield return new Champ(q[k], haut, Fin, haut * .5f, Rect.MinMaxRect(c.xMin, b ? 0 : c.yMin, c.xMax, haut), (x, y) => dehors(x, oy + y), (x, y) => Mathf.Min(b ? y : haut - y, autour(x, oy + y)));
                }
                else if (e.Partition == EcuLu.ECARTELE_EN_SAUTOIR)
                {
                    // Le chef et la pointe d'un seul tenant, puis chaque flanc, deux fois plus grand.
                    yield return new Champ(q[0], Haut, Fin, Milieu, c, dehors, autour);
                    for (int k = 0; k < 2; k++)
                    {
                        float ox = k * .5f; yield return new Champ(q[1], Haut * 2, Fin * 2, Milieu * 2, Rect.MinMaxRect(k == 0 ? c.xMin * 2 : 0, c.yMin * 2, k == 0 ? 1 : 1 - (1 - c.xMax) * 2, Haut * 2),
                            (x, y) => dehors(ox + x / 2, y / 2) * 2, (x, y) => Mathf.Min(AuFlanc(ox + x / 2, y / 2), autour(ox + x / 2, y / 2)) * 2, Rect.MinMaxRect(0, Milieu * 2 - .6f, 1, Milieu * 2 + .6f));
                    }
                }
            }
            // La distance d'un point à l'un des flancs que taille un sautoir, positive dedans.
            float AuFlanc(float x, float y) => (Mathf.Abs(x - .5f) * Milieu - Mathf.Abs(y - Milieu) * .5f) / Mathf.Sqrt(Milieu * Milieu + .25f);

            internal Color En(float x, float y)
            {
                Color c = Dessous(x, y); if (petit == null) return c; float u = (x - .5f) / PETIT + .5f, v = (y - Milieu) / PETIT + PROPORTION / 2, d = AuBord(u, v) * PETIT;
                return d <= -TRAIT_DU_PETIT / Fin ? c : d <= 0 ? Assombrir(c, .42f) : petit.En(u, v);
            }
            Color Dessous(float x, float y)
            {
                float coupe = Haut * COUPE, moitie = Haut * MILIEU;
                switch (e.Partition)
                {
                    case EcuLu.ECARTELE: { bool d = x >= .5f, b = y >= coupe; return Filet(quartiers[(b ? 2 : 0) + (d ? 1 : 0)].En((d ? x - .5f : x) * 2, (b ? y - coupe : y) * 2), Mathf.Min(Mathf.Abs(x - .5f), Mathf.Abs(y - coupe))); }
                    case EcuLu.PARTI: { int n = quartiers.Length, k = Mathf.Clamp((int)(x * n), 0, n - 1); float u = x * n - k; return Filet(quartiers[k].En(u, y * n), Mathf.Min(k > 0 ? u : 1, k < n - 1 ? 1 - u : 1) / n); }
                    case EcuLu.COUPE: return Filet(quartiers[y < moitie ? 0 : 1].En(x, y < moitie ? y : y - moitie), Mathf.Abs(y - moitie));
                    case EcuLu.ECARTELE_EN_SAUTOIR: { float d = AuFlanc(x, y); return Filet(d < 0 ? quartiers[0].En(x, y) : quartiers[x < .5f ? 1 : 2].En((x < .5f ? x : x - .5f) * 2, y * 2), Mathf.Abs(d)); }
                }
                Color c = Fond((x - Cadre.xMin) / Cadre.width, (y - Cadre.yMin) / Cadre.height, x, y); foreach (var p in pieces) c = p.Sur(c, x, y); return c;
            }
            Color Filet(Color c, float distance) => distance * Fin < .006f ? Assombrir(c, .5f) : c;
            // La partition, comptée sur ce que l'orle laisse voir : `u` et `v` vont de 0 à 1.
            Color Fond(float u, float v, float x, float y)
            {
                int rang = 0;
                if (e.Partition == EcuLu.POINTS_EQUIPOLES) rang = Mathf.Clamp((int)(u * 3), 0, 2) + Mathf.Clamp((int)(v * 3), 0, 2);
                else if (e.Partition == EcuLu.FASCE) rang = Mathf.Max(0, (int)(v * Mathf.Max(2, e.Nombre)));
                else if (e.Partition == EcuLu.BANDE) rang = Mathf.Clamp((int)((y - x + 1) / (Haut + 1) * Mathf.Max(2, e.Nombre)), 0, 63);
                // Des fusées couchées en bande : des losanges allongés, penchés, qui s'emboîtent.
                else if (e.Partition == EcuLu.FUSELE) { const float LONG = .27f, LARGE = .105f; float s = (.42f * x + .91f * y) / LONG, t = (.91f * x - .42f * y) / LARGE; rang = Mathf.FloorToInt((s + t) / 2) + Mathf.FloorToInt((s - t) / 2); }
                return (rang & 1) == 0 ? un : deux;
            }
        }
        static Color Assombrir(Color c, float part) => new Color(c.r * part, c.g * part, c.b * part);

        // --- Les pièces -----------------------------------------------------------------------------------------------------------------------------

        // Une pièce prête à peindre : une forme de l'écu, ou un meuble et les places où il se pose.
        sealed class Piece
        {
            struct Place { internal float X, Y, Large, Haut, Cos, Sin, Rayon; }

            readonly PieceDArmes p; readonly Champ champ; readonly Color un, deux; readonly Meuble meuble; readonly Place[] places;
            // L'épaisseur du trait qui cerne la pièce, et le pas d'où l'on regarde vers le jour.
            readonly float trait, pas;

            internal Piece(PieceDArmes p, Champ champ)
            {
                this.p = p; this.champ = champ; un = MatieresCabinet.Email(p.Emaux[0]); deux = MatieresCabinet.Email(p.Emaux[p.Emaux.Count > 1 ? 1 : 0]); trait = .011f * champ.Fin * (p.Place == EcuLu.SEME ? .5f : 1); pas = .010f * champ.Fin;
                if (EcuLu.PIECES.Contains(p.Nature)) return; meuble = Meuble.De(p.Nature); places = Placer().ToArray();
            }

            internal Color Sur(Color c, float x, float y)
            {
                if (meuble == null) { float vu = p.Contournee ? 1 - x : x, d = Forme(vu, y, out bool second); return d <= -trait ? c : Poser(c, second ? deux : un, d, Forme(vu - (p.Contournee ? -pas : pas), y - pas, out _), 0); }
                if (meuble.DePleinChamp)
                {
                    float parHaut = 120 / champ.Haut, u = p.Contournee ? 100 - 100 * x : 100 * x, v = parHaut * y, d = meuble.Distance(u, v) / 100;
                    return d <= -trait ? c : Poser(c, Color.Lerp(un, deux, meuble.Second(u, v)), d, meuble.Distance(u - (p.Contournee ? -100 : 100) * pas, v - parHaut * pas) / 100, meuble.Encre(u, v));
                }
                foreach (var q in places)
                {
                    float dx = x - q.X, dy = y - q.Y; if (dx * dx + dy * dy > q.Rayon * q.Rayon) continue; Vers(q, dx, dy, out float u, out float v); float mesure = Mathf.Min(q.Large, q.Haut), d = meuble.Distance(u, v) * mesure; if (d <= -trait) continue;
                    Vers(q, dx - pas, dy - pas, out float s, out float t); c = Poser(c, Color.Lerp(un, deux, meuble.Second(u, v)), d, meuble.Distance(s, t) * mesure, meuble.Encre(u, v));
                }
                return c;
            }
            // Un point, compté depuis une place, dans la boîte du meuble.
            void Vers(in Place q, float dx, float dy, out float u, out float v)
            {
                u = (dx * q.Cos + dy * q.Sin) / q.Large; if (p.Contournee) u = -u; u += (meuble.X0 + meuble.X1) / 2; v = (dy * q.Cos - dx * q.Sin) / q.Haut + (meuble.Y0 + meuble.Y1) / 2;
            }
            // Ce que la pièce fait d'un point à `d` de son bord : un trait sombre autour, puis son émail, qui prend le jour du côté d'en haut à gauche ; `plusHaut` : la même distance, un pas vers le jour.
            Color Poser(Color dessous, Color email, float d, float plusHaut, float encre)
            {
                if (d <= 0) return Assombrir(dessous, .42f); bool sombre = email.r + email.g + email.b < .75f; float bombe = Mathf.Clamp((d - plusHaut) / pas, -1, 1) * Mathf.Clamp01(1 - d / (3 * trait));
                Color c = Assombrir(email, 1 + (sombre ? .6f : .22f) * bombe); return sombre ? Color.Lerp(c, new Color(.42f, .38f, .34f), .55f * encre) : Assombrir(c, 1 - .58f * encre);
            }

            // --- Les formes de l'écu : la distance d'un point à leur bord, positive dedans ---
            float Forme(float x, float y, out bool second)
            {
                second = false; float c = champ.Milieu, pente = Mathf.Sqrt(c * c + .25f), travers = ((x - .5f) * c - (y - c) * .5f) / pente, long_ = ((x - .5f) * .5f + (y - c) * c) / pente; var cadre = champ.Cadre;
                switch (p.Nature)
                {
                    case EcuLu.CROIX: return .115f - Mathf.Min(Mathf.Abs(x - .5f), Mathf.Abs(y - c));
                    case EcuLu.SAUTOIR: return .095f - Mathf.Min(Mathf.Abs(travers), Mathf.Abs((x - .5f) * c + (y - c) * .5f) / pente);
                    case EcuLu.CHEF: return champ.Haut * .33f - y;
                    case EcuLu.CHEF_ENDENTE: return .7f * (champ.Haut * .27f + .13f * Mathf.Abs(Mathf.Repeat((x - .5f) * 4.5f, 1) * 2 - 1) - y);
                    case EcuLu.FASCE: return .16f - Mathf.Abs(y - c);
                    case EcuLu.PAL: { float large = cadre.width / (2 * p.Nombre + 1); return large * (.5f - Mathf.Abs(Mathf.Repeat((x - cadre.xMin) / large, 2) - 1.5f)); }
                    // À plusieurs, des cotices de même pas ; contournées, ce sont des barres.
                    case EcuLu.COTICE: { const float ECART = .27f; float bout = (p.Nombre - 1) / 2f; return .05f - Mathf.Abs(travers - (Mathf.Clamp(Mathf.Round(travers / ECART + bout), 0, p.Nombre - 1) - bout) * ECART); }
                    // De deux émaux, une bande est componée : ses compons se suivent.
                    case EcuLu.BANDE: second = p.Emaux.Count > 1 && (Mathf.FloorToInt(long_ / .17f) & 1) == 1; return (p.Emaux.Count > 1 ? .085f : .125f) - Mathf.Abs(travers);
                    case EcuLu.BANDE_ECHIQUETEE:
                        {
                            const float ECART = .29f, DEMI = .078f, CARREAU = 2 * DEMI / 3; float bout = (p.Nombre - 1) / 2f, k = Mathf.Clamp(Mathf.Round(travers / ECART + bout), 0, p.Nombre - 1) - bout, t = travers - k * ECART;
                            second = ((Mathf.FloorToInt(long_ / CARREAU) + Mathf.FloorToInt((t + DEMI) / CARREAU)) & 1) == 1; return DEMI - Mathf.Abs(t);
                        }
                    case EcuLu.BORDURE: { float large = Champ.LargeurDUneBordure; bool couche = y < cadre.yMin + large; second = p.Emaux.Count > 1 && (((int)((couche ? x : y) * 5.5f) + (x > .5f ? 1 : 0)) & 1) == 1; return large - champ.Bord(x, y); }
                    // Une bordure engrêlée tourne vers le champ les pointes de ses arcs.
                    case EcuLu.BORDURE_ENGRELEE: { float t = Mathf.Repeat((y < cadre.yMin + .12f ? x : y) / .11f, 1) * 2 - 1; return .05f + .055f * (1 - Mathf.Sqrt(Mathf.Max(0, 1 - t * t))) - champ.Bord(x, y); }
                    case EcuLu.LAMBEL:
                        {
                            float haut = champ.HautDuLambel, d = Mathf.Min(.42f - Mathf.Abs(x - .5f), .024f - Mathf.Abs(y - haut)); int n = Mathf.Max(3, p.Nombre);
                            for (int k = 0; k < n; k++) { float milieu = .5f + (k - (n - 1) / 2f) * (n > 3 ? .24f : .3f), bas = y - haut; d = Mathf.Max(d, Mathf.Min(.026f + .13f * Mathf.Max(0, bas) - Mathf.Abs(x - milieu), Mathf.Min(bas, .13f - bas))); }
                            return d;
                        }
                }
                throw new ArgumentException("pièce inconnue : " + p.Nature);
            }

            // --- Les places d'un meuble ---
            Place Poser(float x, float y, float large, float haut = 0, float angle = 0)
            {
                if (haut == 0) haut = large; return new Place { X = x, Y = y, Large = large, Haut = haut, Cos = Mathf.Cos(angle), Sin = Mathf.Sin(angle), Rayon = .5f * Mathf.Sqrt(meuble.Largeur * meuble.Largeur * large * large + meuble.Hauteur * meuble.Hauteur * haut * haut) + 2 * trait };
            }
            IEnumerable<Place> Placer()
            {
                if (meuble.DePleinChamp) return Array.Empty<Place>(); float cote = Mathf.Max(meuble.Largeur, meuble.Hauteur), c = champ.Milieu, pente = Mathf.Sqrt(c * c + .25f); var t = new Vector2(.5f, c) / pente; var coeur = new Vector2(.5f, c);
                switch (p.Place)
                {
                    case EcuLu.SEME: return Semer(cote);
                    case EcuLu.ORLE: return Border(cote);
                    // Sur la bande, ils se tournent avec elle.
                    case EcuLu.EN_BANDE: return Suivre(coeur, t, .10f).Select(q => Poser(q.x, q.y, .23f / cote, 0, Mathf.Atan2(t.y, t.x)));
                    // Moitié au-dessus de la bande, moitié au-dessous.
                    case EcuLu.COTOYANT: { var n = new Vector2(t.y, -t.x) * .285f; return Suivre(coeur + n, t, .11f, 2).Concat(Suivre(coeur - n, t, .11f, 2)).Select(q => Poser(q.x, q.y, .215f / cote)); }
                    case EcuLu.EN_CHEF: return Enumerable.Range(0, p.Nombre).Select(k => Poser(.5f + (k - (p.Nombre - 1) / 2f) * .24f, champ.Cadre.yMin + .215f, .15f / cote));
                    default: return Ranger();
                }
            }
            // Un semé : des rangs décalés d'un demi-pas, coupés au bord du champ comme une étoffe.
            IEnumerable<Place> Semer(float cote)
            {
                float large = champ.Fin > 2 ? .40f : .27f, rang = large * .92f; int rangs = Mathf.CeilToInt(champ.Haut / rang) + 1, colonnes = Mathf.CeilToInt(1 / large) + 1;
                for (int j = 0; j < rangs; j++) for (int i = -colonnes; i <= colonnes; i++) yield return Poser(.5f + (i + (j & 1) * .5f) * large, champ.Cadre.yMin + (j + .55f) * rang, large * .66f / cote);
            }
            // Le long du bord, à égale distance l'un de l'autre, le premier en haut au milieu.
            IEnumerable<Place> Border(float cote)
            {
                const int TOUR = 180; float creux = Champ.LargeurDUneBordure / 2; var coeur = new Vector2(.5f, champ.Milieu); var tour = new List<Vector2>();
                for (int k = 0; k <= TOUR; k++)
                {
                    float a = 2 * Mathf.PI * k / TOUR - Mathf.PI / 2, pres = 0, loin = 2; var vers = new Vector2(Mathf.Cos(a), Mathf.Sin(a)); for (int s = 0; s < 16; s++) { float r = (pres + loin) / 2; var q = coeur + vers * r; if (champ.Bord(q.x, q.y) > creux) pres = r; else loin = r; }
                    tour.Add(coeur + vers * pres);
                }
                float total = 0; for (int k = 0; k < TOUR; k++) total += (tour[k + 1] - tour[k]).magnitude; float fait = 0; int pose = 0;
                for (int k = 0; k < TOUR && pose < p.Nombre; k++) { fait += (tour[k + 1] - tour[k]).magnitude; if (fait < total * pose / p.Nombre) continue; pose++; yield return Poser(tour[k].x, tour[k].y, Champ.LargeurDUneBordure * .92f / cote); }
            }
            // Des points le long d'une ligne du champ, sur ce qu'elle en traverse.
            IEnumerable<Vector2> Suivre(Vector2 passe, Vector2 t, float marge, int parts = 1)
            {
                float a = 0, b = 0; while (a > -1.5f && champ.Bord(passe.x + t.x * (a - .01f), passe.y + t.y * (a - .01f)) > marge) a -= .01f; while (b < 1.5f && champ.Bord(passe.x + t.x * (b + .01f), passe.y + t.y * (b + .01f)) > marge) b += .01f;
                int n = Mathf.Max(1, p.Nombre / parts); for (int k = 0; k < n; k++) yield return passe + t * (n == 1 ? (a + b) / 2 : Mathf.Lerp(a, b, k / (n - 1f)));
            }
            // Au milieu du champ : seul, il l'emplit ; à plusieurs, deux et un ; ou l'un sur l'autre, étirés dans la largeur. L'écu se rétrécit vers le bas : les rangs s'arrêtent là où ils tiennent le plus gros.
            IEnumerable<Place> Ranger()
            {
                bool couche = p.Place == EcuLu.EN_PAL; var rangs = new List<int>(); float jusque = 1; for (int reste = p.Nombre; reste > 0; reste -= rangs[rangs.Count - 1]) rangs.Add(couche ? 1 : p.Nombre == 3 ? Mathf.Min(reste, 2) : Mathf.Min(reste, 3));
                var zone = champ.Zone; List<(float x, float y, float s, float etire)> mieux = null; foreach (float bas in p.Nombre == 1 ? new[] { 1f } : new[] { 1f, .93f, .86f, .79f, .72f }) { var essai = EnRangs(bas, false); if (mieux == null || essai.Min(q => q.s) > mieux.Min(q => q.s)) { mieux = essai; jusque = bas; } }
                if (couche) mieux = EnRangs(jusque, true); float commune = mieux.Min(q => q.s) * (couche ? 1.12f : 1); foreach (var q in mieux) { float s = Mathf.Min(q.s, commune); yield return Poser(q.x, q.y, s * q.etire, s); }

                List<(float x, float y, float s, float etire)> EnRangs(float part, bool etirer)
                {
                    float pasDuRang = zone.height * part / rangs.Count, entre = p.Nombre > 1 ? .012f : 0; var places = new List<(float x, float y, float s, float etire)>();
                    for (int j = 0; j < rangs.Count; j++) for (int i = 0; i < rangs[j]; i++)
                    {
                        float x0 = Mathf.Lerp(zone.xMin, zone.xMax, i / (float)rangs[j]), x1 = Mathf.Lerp(zone.xMin, zone.xMax, (i + 1f) / rangs[j]), y0 = zone.yMin + j * pasDuRang, y1 = y0 + pasDuRang; bool seulDuRang = rangs[j] == 1;
                        float Ici(float x, float y) => Mathf.Min(champ.Libre(x, y), p.Nombre == 1 ? 9 : Mathf.Min(seulDuRang ? 9 : Mathf.Min(x - x0, x1 - x), Mathf.Min(y - y0, y1 - y)) - entre);
                        var seul = Loger(Ici, x0, x1, y0, y1, 1); if (etirer) foreach (float etire in new[] { 1.32f, 1.24f, 1.16f, 1.08f }) { var large = Loger(Ici, x0, x1, y0, y1, etire); if (large.s > seul.s * .97f) { seul = large; break; } }
                        places.Add(seul);
                    }
                    return places;
                }
            }
            // La plus grande échelle à laquelle le meuble, étiré de tant, tient là où `libre` est positif ; et la place où il y est le plus au large.
            (float x, float y, float s, float etire) Loger(Func<float, float, float> libre, float x0, float x1, float y0, float y1, float etire)
            {
                const int ESSAIS = 9, COLONNES = 7, RANGEES = 11; float petite = 0, grande = Mathf.Min((x1 - x0) / (meuble.Largeur * etire), (y1 - y0) / meuble.Hauteur), x = (x0 + x1) / 2, y = (y0 + y1) / 2, mx = (meuble.X0 + meuble.X1) / 2, my = (meuble.Y0 + meuble.Y1) / 2;
                for (int essai = 0; essai < ESSAIS; essai++)
                {
                    float s = essai == 0 ? grande : (petite + grande) / 2, demiL = s * etire * meuble.Largeur / 2, demiH = s * meuble.Hauteur / 2, mieux = 0; bool tient = false;
                    for (int j = 0; j < RANGEES; j++) for (int i = 0; i < COLONNES; i++)
                    {
                        float cx = Mathf.Lerp(x0 + demiL, x1 - demiL, i / (COLONNES - 1f)), cy = Mathf.Lerp(y0 + demiH, y1 - demiH, j / (RANGEES - 1f)), auLarge = float.MaxValue;
                        foreach (var q in meuble.Contour) { auLarge = Mathf.Min(auLarge, libre(cx + (p.Contournee ? mx - q.x : q.x - mx) * s * etire, cy + (q.y - my) * s)); if (auLarge < mieux) break; }
                        if (auLarge > mieux || !tient && auLarge >= 0) { mieux = auLarge; tient = true; x = cx; y = cy; }
                    }
                    if (tient) petite = s; else grande = s; if (tient && essai == 0) break;
                }
                return (x, y, petite, etire);
            }
        }
    }
}
