using System;
using System.Collections.Generic;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Ce dont une pièce du cabinet est faite. Une plaque se peint une fois et s'étire sans se déformer : ses bords et ses coins gardent leur taille.
    public enum Plaque
    {
        Panneau, Bandeau, Entete, Infobulle, Bouton, Survol, Presse, Choisi, Eteint, Engagement, EngagementSurvol, Foyer, Ombre, Rail, Plein, Filet, Degrade, Trame,
        FanionDanger, FanionAttention, FanionInformation, FanionBonne, FanionSurvol, Pastille, Pointe, Jour, Voile, Rhumb
    }

    // Matières de présentation déterministes, sans donnée ni aléa du monde.
    public static class MatieresCabinet
    {
        // Ce que l'ombre d'un panneau déborde de lui, en points de la toile.
        public const float DEBORD_DE_L_OMBRE = 14;
        // La taille d'un fanion d'alerte, d'une pointe de vitesse, d'une pastille de compte et du repère du jour : elles ne s'étirent pas.
        public static readonly Vector2 FANION = new Vector2(44, 48), POINTE = new Vector2(14, 20), PASTILLE = new Vector2(18, 18), JOUR = new Vector2(9, 22);
        const int DENSITE = 2; // deux texels par point : un trait d'un point reste net sur un écran deux fois plus fin
        static readonly Dictionary<Plaque, Sprite> plaques = new Dictionary<Plaque, Sprite>();
        public static Sprite De(Plaque plaque)
        {
            if (plaques.TryGetValue(plaque, out var sprite) && sprite != null) return sprite;
            var (l, h, bord) = Mesures(plaque); int large = l * DENSITE, haut = h * DENSITE; var texture = new Texture2D(large, haut, TextureFormat.RGBA32, false) { name = plaque.ToString(), wrapMode = plaque == Plaque.Trame ? TextureWrapMode.Repeat : TextureWrapMode.Clamp };
            texture.SetPixels(Peindre(plaque)); texture.Apply(false, false); float b = bord * DENSITE;
            return plaques[plaque] = Sprite.Create(texture, new Rect(0, 0, large, haut), new Vector2(.5f, .5f), 100 * DENSITE, 0, SpriteMeshType.FullRect, new Vector4(b, b, b, b));
        }

        // La taille d'une plaque en points, et la largeur de ses bords qui ne s'étirent pas.
        static (int largeur, int hauteur, int bord) Mesures(Plaque p) =>
            p == Plaque.Panneau || p == Plaque.Infobulle ? (64, 64, 16) : p == Plaque.Ombre ? (64, 64, 28) : p == Plaque.Rail ? (12, 7, 2) : p == Plaque.Plein ? (12, 5, 1) : p == Plaque.Filet ? (96, 1, 0) : p == Plaque.Degrade ? (4, 16, 0) : p == Plaque.Voile ? (4, 48, 0) : p == Plaque.Rhumb ? (8, 3, 0) : p == Plaque.Trame ? (64, 64, 0)
            : p == Plaque.Bandeau || p == Plaque.Entete ? (8, 32, 2) : p == Plaque.Pastille ? ((int)PASTILLE.x, (int)PASTILLE.y, 0) : p == Plaque.Pointe ? ((int)POINTE.x, (int)POINTE.y, 0) : p == Plaque.Jour ? ((int)JOUR.x, (int)JOUR.y, 0)
            : p >= Plaque.FanionDanger && p <= Plaque.FanionSurvol ? ((int)FANION.x, (int)FANION.y, 0) : (32, 32, 6);

        // Une teinte écrite « #RRVVBB », puis son opacité s'il y en a une. Des écus se composent sur plusieurs fils pendant que l'écran se peint : rien n'est gardé ici.
        static Color Teindre(string hex) => new Color32(Octet(hex, 1), Octet(hex, 3), Octet(hex, 5), hex.Length > 7 ? Octet(hex, 7) : (byte)255);
        static byte Octet(string hex, int rang) => (byte)(16 * Chiffre(hex[rang]) + Chiffre(hex[rang + 1])); static int Chiffre(char c) => c <= '9' ? c - '0' : (c | 32) - 'a' + 10;
        static readonly Color CERNE = Teindre("#0D0B09"), RIEN = new Color(0, 0, 0, 0);

        // Les émaux d'un écu, tels qu'un peintre de 1400 les broie : les deux métaux, puis les couleurs. Et ce qui le borde : son cerne, et le laiton de son orle.
        public static Color Email(string nom) => Teindre(nom == "or" ? "#D9AE4A" : nom == "argent" ? "#E6DFD0" : nom == "gueules" ? "#96281F" : nom == "azur" ? "#2F5486" : nom == "sable" ? "#26221F" : nom == "sinople" ? "#3D6B40" : nom == "pourpre" ? "#6E3557" : throw new System.ArgumentException("émail inconnu : " + nom));
        internal static Color CerneDeLEcu => CERNE; internal static Color OrleDeLEcu(float bas) => Color.Lerp(Teindre("#D2B062"), Teindre("#7A6638"), bas);

        // Une plaque bordée : son dégradé (le haut, le bas), son filet et l'épaisseur du filet.
        static (Color haut, Color bas, Color filet, float epaisseur) Bordee(Plaque p)
        {
            (string h, string b, string f, float e) = p == Plaque.Panneau ? ("#2A251FF5", "#1A1714FA", "#564B38", 1f) : p == Plaque.Infobulle ? ("#181512FA", "#100E0CFA", "#A8683C", 1f) : p == Plaque.Survol ? ("#5C4E33", "#3E3422", "#D2B062", 1f) : p == Plaque.Presse ? ("#241F19", "#2E2820", "#A98C4E", 1f)
                : p == Plaque.Choisi ? ("#6B572E", "#3F321A", "#D2B062", 2f) : p == Plaque.Eteint ? ("#25221E", "#211E1A", "#39342B", 1f) : p == Plaque.Engagement ? ("#8B3128", "#5A1A15", "#C9604C", 1f) : p == Plaque.EngagementSurvol ? ("#A33D32", "#6E221B", "#F0B08E", 1f) : ("#40382D", "#2B261F", "#64573F", 1f);
            return (Teindre(h), Teindre(b), Teindre(f), e);
        }

        // Les pixels d'une plaque, rang du bas d'abord. Rien n'y vient du hasard ni du monde.
        public static Color[] Peindre(Plaque plaque)
        {
            var (l, h, bord) = Mesures(plaque); int large = l * DENSITE, haut = h * DENSITE; var pixels = new Color[large * haut];
            for (int j = 0; j < haut; j++) for (int i = 0; i < large; i++) pixels[(haut - 1 - j) * large + i] = Point(plaque, (i + .5f) / DENSITE, (j + .5f) / DENSITE, l, h, bord);
            return pixels;
        }

        // La couleur d'un point, compté depuis le coin haut gauche de la plaque.
        static Color Point(Plaque p, float x, float y, float l, float h, float marge)
        {
            float t = Mathf.InverseLerp(marge, h - marge, y), cote = Mathf.Min(x, l - x), pied = Mathf.Min(y, h - y), bord = Mathf.Min(cote, pied);
            switch (p)
            {
                case Plaque.Bandeau: return y > h - 1 ? Teindre("#8D7848") : Color.Lerp(Teindre("#30291F"), Teindre("#1A1613"), t);
                case Plaque.Entete: return y > h - 1 ? Teindre("#8D7848") : Color.Lerp(Teindre("#3F3528"), Teindre("#261F18"), t);
                case Plaque.Foyer: return bord < 2 ? Teindre("#F1E6CF") : RIEN;
                case Plaque.Rail: return bord < 1 ? Teindre("#4A4235") : Teindre("#0C0B09");
                case Plaque.Plein: return Color.Lerp(Color.white, new Color(.66f, .62f, .56f), y / h);
                case Plaque.Filet: { var c = Teindre("#7D6B45"); c.a = Mathf.Lerp(1, .08f, x / l); return c; }
                case Plaque.Degrade: return new Color(1, 1, 1, Mathf.Lerp(.92f, .58f, y / h));
                // Au pied d'une image, l'ombre où s'écrit ce qu'elle montre.
                case Plaque.Voile: { var c = Teindre("#100D0A"); float b = y / h; c.a = .90f * b * b * (3 - 2 * b); return c; }
                case Plaque.Trame: { float g = ((Mathf.FloorToInt(x * DENSITE) * 73 + Mathf.FloorToInt(y * DENSITE) * 151 + Mathf.FloorToInt(y * DENSITE) / 3 * 41) % 31 - 15) / 15f; return new Color(g > 0 ? 1 : 0, g > 0 ? .93f : 0, g > 0 ? .8f : 0, Mathf.Abs(g) * (g > 0 ? .018f : .05f)); }
                // Un trait d'un point, aux bords fondus : il reste lisse quand on le tourne.
                case Plaque.Rhumb: return new Color(1, 1, 1, Mathf.Clamp01(1.5f - 2 * Mathf.Abs(y - h / 2)));
                case Plaque.Ombre: { float d = Mathf.Min(1, Coin(x, y, l, h, 20) / 20f); return new Color(0, 0, 0, .52f * d * d * (3 - 2 * d)); }
                case Plaque.Pastille: return Contour(l / 2 - 1 - Vector2.Distance(new Vector2(x, y), new Vector2(l / 2, h / 2)), Teindre("#14110E"), Color.white);
                case Plaque.Pointe: { float d = Mathf.Abs(y - h / 2) / (h / 2) * 5.5f; float dedans = Mathf.Min(x - (5.5f - d), l - 5.5f + (5.5f - d) - x); var c = Color.white; c.a = Mathf.Clamp01((dedans - .4f) * DENSITE + .5f); return c; }
                case Plaque.Jour: { float large = y < 6 ? 4f * (1 - y / 6f) + 1.4f : 1.4f; return Contour(large - Mathf.Abs(x - l / 2), Teindre("#F1E6CF"), CERNE); }
            }
            if (p >= Plaque.FanionDanger && p <= Plaque.FanionSurvol) return Fanion(p, x, y, l, h);
            var (enHaut, enBas, filet, e) = Bordee(p); bool grand = p == Plaque.Panneau || p == Plaque.Infobulle;
            if (cote + pied < (grand ? 2.6f : 1.6f)) return RIEN; // les coins sont abattus
            if (bord < 1 || cote + pied < (grand ? 4f : 2.8f)) return CERNE;
            if (p == Plaque.Panneau && Ferrure(cote, pied) is Color fer) return fer;
            if (bord < 1 + e || cote + pied < (grand ? 5.4f : 3.8f + e)) return filet;
            var fond = Color.Lerp(enHaut, enBas, t); if (y < 2 + e && p != Plaque.Presse && p != Plaque.Eteint) fond = Color.Lerp(fond, Color.white, .09f); return fond;
        }

        // Aux quatre coins d'un panneau, une équerre de laiton et son clou.
        static Color? Ferrure(float cote, float pied)
        {
            float clou = Vector2.Distance(new Vector2(cote, pied), new Vector2(6.5f, 6.5f)); if (clou < 1.5f) return Teindre("#D2B062"); if (clou < 2.3f) return Teindre("#6B5A34");
            float loin = Mathf.Max(cote, pied), pres = Mathf.Min(cote, pied); if (pres < 2.5f && loin < 14 && cote + pied >= 4f) return Color.Lerp(Teindre("#C3A25A"), Teindre("#7A6638"), loin / 14f); return null;
        }

        // La distance au bord d'un rectangle aux coins ronds, nulle dehors.
        static float Coin(float x, float y, float l, float h, float rayon)
        {
            float cx = Mathf.Min(x, l - x), cy = Mathf.Min(y, h - y); if (cx >= rayon || cy >= rayon) return Mathf.Min(cx, cy);
            return Mathf.Max(0, rayon - Vector2.Distance(new Vector2(cx, cy), new Vector2(rayon, rayon)));
        }

        // Une forme pleine et son trait d'un point, à bords lissés ; `dedans` est la distance au bord, positive à l'intérieur.
        static Color Contour(float dedans, Color plein, Color trait) { var c = Color.Lerp(trait, plein, Mathf.Clamp01((dedans - 1) * DENSITE + .5f)); c.a = Mathf.Clamp01(dedans * DENSITE + .5f); return c; }

        // Un fanion : droit en haut, en pointe en bas. Sa teinte dit la gravité ; son liseré, plus clair, le détache de la carte.
        static Color Fanion(Plaque p, float x, float y, float l, float h)
        {
            const float POINTE_DU_FANION = 9; float bas = h - 1 - POINTE_DU_FANION * Mathf.Abs(x - l / 2) / (l / 2), dedans = Mathf.Min(Mathf.Min(x, l - x), Mathf.Min(y, (bas - y) * .92f));
            var (haut, pied, lisere) = p == Plaque.FanionDanger ? ("#96301F", "#4E120E", "#E58A6C") : p == Plaque.FanionAttention ? ("#83621F", "#41300F", "#DDAE52") : p == Plaque.FanionInformation ? ("#435E6B", "#1F2E36", "#8FB4C0") : p == Plaque.FanionBonne ? ("#506F45", "#263521", "#9DBF8B") : ("#FFFFFF33", "#FFFFFF11", "#F1E6CF");
            if (dedans <= 0) return new Color(0, 0, 0, Mathf.Clamp01(dedans * DENSITE + 1)); if (dedans < 1 && p != Plaque.FanionSurvol) return CERNE; if (dedans < 2) return Teindre(lisere);
            var c = Color.Lerp(Teindre(haut), Teindre(pied), y / h); return p != Plaque.FanionSurvol && dedans > 3 && dedans < 3.6f ? Color.Lerp(c, Teindre(lisere), .35f) : c;
        }

        // Le parchemin nu de la carte, tel que `Terre.hlsl` le peint : son grain et ses fibres, sur une planche qui se répète sans couture. Et ce que le temps y a laissé, étiré sur
        // toute une feuille : de larges taches, et des bords brunis par les mains.
        static Sprite parchemin, brunissure;
        public static Sprite Parchemin
        {
            get
            {
                if (parchemin != null) return parchemin; const int cote = BruitDeCarte.COTE; byte[] hasard = BruitDeCarte.Octets; var pixels = new Color32[cote * cote]; Color nu = SocleInterface.Couleur("papier").linear * new Color(.97f, .925f, .835f);
                for (int y = 0; y < cote; y++) for (int x = 0; x < cote; x++)
                {
                    // Le grain de la pâte, à deux tailles, puis ses fibres, couchées dans les deux sens de la trame.
                    float grain = .5f * BruitDeCarte.En(hasard, 3, 3 * x + 1.5, 3 * y + 1.5, cote) + .5f * BruitDeCarte.En(hasard, 1, 7 * x + 3.5, 7 * y + 3.5, cote) - .5f, fibres = .5f * BruitDeCarte.En(hasard, 2, 2 * x + 1, 13 * y + 6.5, cote) + .5f * BruitDeCarte.En(hasard, 0, 11 * x + 5.5, 2 * y + 1, cote) - .5f;
                    var c = nu * (1 + .10f * grain + .055f * fibres + .035f * (BruitDeCarte.En(hasard, 1, x + .5, y + .5, cote) - .5f)); c = c.gamma; c.a = 1; pixels[y * cote + x] = c;
                }
                return parchemin = EnSprite("Parchemin", cote, cote, pixels, TextureWrapMode.Repeat);
            }
        }
        public static Sprite Brunissure
        {
            get
            {
                if (brunissure != null) return brunissure; const int large = 192, haut = 108; byte[] hasard = BruitDeCarte.Octets; var pixels = new Color32[large * haut]; Color brun = Teindre("#7C4A1C");
                for (int y = 0; y < haut; y++) for (int x = 0; x < large; x++)
                {
                    float u = (x + .5f) / haut, v = (y + .5f) / haut, vaste = BruitDeCarte.En(hasard, 0, u, v, 2.6), moyen = BruitDeCarte.En(hasard, 1, u, v, .9), bord = Mathf.Min(Mathf.Min(u, large / (float)haut - u), Mathf.Min(v, 1 - v)) + .10f * (moyen - .5f);
                    float mains = 1 - Mathf.Clamp01(bord / .34f); var c = brun; c.a = .11f * Mathf.SmoothStep(0, 1, Mathf.Clamp01((.65f * vaste + .35f * moyen - .40f) / .42f)) + .50f * mains * mains * mains; pixels[y * large + x] = c;
                }
                return brunissure = EnSprite("Brunissure", large, haut, pixels, TextureWrapMode.Clamp);
            }
        }
        static Sprite EnSprite(string nom, int large, int haut, Color32[] pixels, TextureWrapMode bouts)
        {
            var texture = new Texture2D(large, haut, TextureFormat.RGBA32, false) { name = nom, wrapMode = bouts, filterMode = FilterMode.Bilinear }; texture.SetPixels32(pixels); texture.Apply(false, true);
            return Sprite.Create(texture, new Rect(0, 0, large, haut), new Vector2(.5f, .5f), 100, 0, SpriteMeshType.FullRect);
        }

        static Sprite papier, cuir, commande, sceau;
        public static Sprite Papier => papier != null ? papier : papier = Fabriquer(false, false);
        public static Sprite Cuir => cuir != null ? cuir : cuir = Fabriquer(true, false);
        public static Sprite Commande => commande != null ? commande : commande = Fabriquer(true, true);
        static Sprite Fabriquer(bool sombre, bool bouton)
        {
            const int taille = 128;
            var texture = new Texture2D(taille, taille, TextureFormat.RGBA32, false);
            texture.name = sombre ? "Cuir et laiton" : "Papier de chiffon";
            var pixels = new Color[taille * taille];
            Color fond = sombre ? Color.white : SocleInterface.Couleur("papier");
            for (int y = 0; y < taille; y++)
                for (int x = 0; x < taille; x++)
                {
                    int bord = Mathf.Min(x, y, taille - 1 - x, taille - 1 - y);
                    float grain = ((x * 73 + y * 151 + x * y * 3) % 31 - 15) / 3000f;
                    float lumiere = .018f * y / taille + grain;
                    Color c = fond + new Color(lumiere, lumiere, lumiere, 0);
                    if (sombre) c = new Color(.86f + lumiere, .86f + lumiere, .86f + lumiere, 1);
                    if (bord < 2) c = sombre ? new Color(.32f, .30f, .25f) : SocleInterface.Couleur("fond");
                    else if (bord == 3) c = sombre ? new Color(.76f, .68f, .51f) : SocleInterface.Couleur("or");
                    else if (bord < 8 && !bouton) c *= .94f;
                    c.a = 1; pixels[y * taille + x] = c;
                }
            texture.SetPixels(pixels); texture.Apply(false, true);
            return Sprite.Create(texture, new Rect(0, 0, taille, taille), new Vector2(.5f, .5f), 100, 0,
                SpriteMeshType.FullRect, new Vector4(12, 12, 12, 12));
        }
        public static Sprite SceauDeCire => sceau != null ? sceau : sceau = FabriquerSceau();

        public static void Habiller(Image image, bool sombre = false, bool bouton = false)
        {
            image.sprite = bouton ? Commande : sombre ? Cuir : Papier;
            image.type = Image.Type.Sliced;
            image.color = sombre && !bouton ? SocleInterface.Couleur("fond") : Color.white;
        }
        // Le sceau du registre : de la cire `sang`, un anneau clair et une croix creusée qui se compensent.
        static Sprite FabriquerSceau()
        {
            const int taille = 64;
            var texture = new Texture2D(taille, taille, TextureFormat.RGBA32, false) { name = "Cire du registre" };
            Color sang = SocleInterface.Couleur("sang");
            for (int y = 0; y < taille; y++)
                for (int x = 0; x < taille; x++)
                {
                    float dx = x - 31.5f, dy = y - 31.5f, r = Mathf.Sqrt(dx * dx + dy * dy), bord = 29 + Mathf.Sin(Mathf.Atan2(dy, dx) * 11) * 1.2f;
                    Color c = sang;
                    if (r > 22 && r < 25) c = Color.Lerp(sang, Color.white, .12f);
                    if ((Mathf.Abs(dx) < 2 && Mathf.Abs(dy) < 13) || (Mathf.Abs(dy) < 2 && Mathf.Abs(dx) < 9)) c *= .7f;
                    c.a = Mathf.Clamp01(bord - r); texture.SetPixel(x, y, c);
                }
            texture.Apply(false, false);
            return Sprite.Create(texture, new Rect(0, 0, taille, taille), new Vector2(.5f, .5f));
        }
    }
}
