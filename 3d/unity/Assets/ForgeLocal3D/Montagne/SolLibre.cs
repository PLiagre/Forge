using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;

namespace Forge.Montagne
{
    // Le sol que rien ne retient, mètre par mètre : ni rue, ni parcelle, libre ou bâtie, ni mur ou ouvrage d'aucune étape, ni eau, ni
    // champ, ni bois, ni rocher. Ce qu'une scène y prend se referme : la suivante s'en écarte. Il dit aussi par où l'on peut marcher.
    // Tout vient du site servi.
    public sealed class SolLibre
    {
        const float RAIDE = 0.5f, A_PIC = 1.1f, MARGE = 70; // les pentes où l'on ne s'installe plus, puis où l'on ne passe plus
        // Ce qui tient une case : rien ; la marge d'une chose, où l'on passe sans s'installer ; une chose qu'on ne traverse pas ; une rue.
        public const byte RIEN = 0, BORD = 1, PLEIN = 2, RUE = 3;
        readonly SiteLu site; readonly int2 coin, cote; readonly byte[] cases;

        // Celui de la ville et de ses abords.
        public SolLibre(SiteLu s) : this(s, Etendue(s), false) { }
        // Celui d'un bout de campagne, pour une armée : elle campe dans les champs et abat les bois.
        public SolLibre(SiteLu s, float2 bas, float2 haut) : this(s, (bas, haut), true) { }
        static (float2 bas, float2 haut) Etendue(SiteLu s)
        {
            float2 bas = float.MaxValue, haut = float.MinValue; void Voir(float2 p) { bas = math.min(bas, p); haut = math.max(haut, p); }
            foreach (var l in s.Lots) { Voir(P(l.A)); Voir(P(l.B)); }
            foreach (var e in s.Enceintes) foreach (var c in e.Contour) Voir(P(c)); return (bas - MARGE, haut + MARGE);
        }
        SolLibre(SiteLu s, (float2 bas, float2 haut) zone, bool campagne)
        {
            site = s; float2 bord = P(s.Coin), fin = bord + s.Pas * (s.Cote - 1); coin = (int2)math.floor(math.max(zone.bas, bord)); cote = math.max(1, (int2)math.ceil(math.min(zone.haut, fin)) - coin); cases = new byte[cote.x * cote.y];

            foreach (var l in s.Lots) { Cadre(P(l.A), P(l.Vers), -1, l.Largeur + 1, -1.5f, l.Fond + 1); Cadre(P(l.A), P(l.Vers), -0.3f, l.Largeur + 0.3f, 0, l.Fond + 0.3f, PLEIN); }
            if (s.Cour != null) Contour(s.Cour, 2, PLEIN); if (!campagne) foreach (var c in s.Champs) Contour(c.Contour, 1, PLEIN);
            // Un mur prend son épaisseur du côté de la ville, et le couloir de ses défenseurs. Celui qui reste à bâtir garde la place de ses échafaudages.
            for (int k = 0; k < s.Enceintes.Count; k++)
            {
                var c = s.Enceintes[k].Contour; var avant = k > 0 ? s.Enceintes[k - 1].Contour : null;
                for (int i = 0; i + 1 < c.Length; i++)
                {
                    float2 a = P(c[i]), b = P(c[i + 1]), d = math.normalize(b - a); int deja = avant == null ? 0 : Array.IndexOf(avant, c[i]); bool debout = avant == null || deja >= 0 && deja + 1 < avant.Length && avant[deja + 1] == c[i + 1];
                    Cadre(a, d, -1, math.distance(a, b) + 1, -3.5f, debout ? COULOIR : 6); if (debout) Cadre(a, d, -1, math.distance(a, b) + 1, -0.6f, Ouvrages.EPAISSEUR, PLEIN);
                }
                foreach (var p in c) Fermer(P(p), s.Enceintes[k].Portes.Any(q => UnityEngine.Vector2.Distance(q.ou, p) < 1) ? 8 : 4.6f);
            }
            foreach (var o in s.Ouvrages)
                if (o.Points != null) for (int i = 0; i + 1 < o.Points.Length; i++) Bande(P(o.Points[i]), P(o.Points[i + 1]), 4.5f, PLEIN);
                else { math.sincos(math.radians(o.Cap), out float si, out float co); float2 le = new float2(co, -si) * math.max(3, o.Travees * KitDeMontagne.TRAVEE / 2); Bande(P(o.Milieu) - le, P(o.Milieu) + le, 8.5f, PLEIN); }
            foreach (var o in s.Communs)
            {
                var (x, z, demi) = Assiette(o); float2 coin = P(o.Milieu) - x * demi.x - z * demi.y; Cadre(coin, x, 0, demi.x * 2, 0, demi.y * 2, PLEIN);
                Cadre(coin, x, -1.5f, demi.x * 2 + 1.5f, Ouvre(o) ? -PARVIS : -1.5f, demi.y * 2 + 1.5f);
            }
            foreach (var q in s.Ponts) { math.sincos(math.radians(q.Cap), out float si, out float co); float2 le = new float2(co, -si) * (q.Arches * Ouvrages.ARCHE / 2 + 17); Bande(P(q.Milieu) - le, P(q.Milieu) + le, 5); }
            // Une terrasse garde son bord, et le talus que son mur remplace.
            foreach (var t in s.Terrasses) for (int i = 0; i < t.Contour.Length; i++)
                {
                    float2 a = P(t.Contour[i]), b = P(t.Contour[(i + 1) % t.Contour.Length]), d = math.normalize(b - a), dedans = new float2(-d.y, d.x); float2 m = t.Contour.Select(P).Aggregate((u, v) => u + v) / t.Contour.Length; bool gauche = math.dot(m - a, dedans) > 0;
                    Cadre(gauche ? a : b, gauche ? d : -d, -9, math.distance(a, b) + 9, -9.5f, 2.4f); Bande(a, b, 1.2f, PLEIN);
                }
            if (s.Carriere != null) { var c = s.Carriere; math.sincos(math.radians(c.Cap), out float si, out float co); float2 x = new float2(co, -si), z = new float2(si, co); Cadre(P(c.Milieu) - x * c.Largeur / 2 - z * c.Profondeur / 2, x, -5, c.Largeur + 5, -5, c.Profondeur + 5, PLEIN); }
            for (int j = 0; j < cote.y; j++) for (int i = 0; i < cote.x; i++)
                {
                    int k = j * cote.x + i; if (cases[k] == PLEIN) continue; float2 p = coin + new float2(i, j) + 0.5f; float pente = Pente(p);
                    if (pente > A_PIC) cases[k] = PLEIN; else if (pente > RAIDE || !campagne && Bois(p) > 0.2f) cases[k] = BORD;
                }
            for (int i = 0; i + 1 < s.Eau.Length; i++) { Bande(P(s.Eau[i]), P(s.Eau[i + 1]), s.LargeurDeLEau / 2 + RIVE); Bande(P(s.Eau[i]), P(s.Eau[i + 1]), s.LargeurDeLEau / 2 + 1, PLEIN); }
            // Une rue passe un mur par sa porte et la rivière par son pont : elle l'emporte sur tout.
            Contour(s.Place, 2); Contour(s.Place, 0, RUE);
            foreach (var r in s.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) { Bande(P(r.Axe[i]), P(r.Axe[i + 1]), r.LargeurM / 2 + 1.2f); Bande(P(r.Axe[i]), P(r.Axe[i + 1]), math.max(1, r.LargeurM / 2 - 0.4f), RUE); }
        }

        // Le sol d'un bâtiment commun et de ce qu'on range contre lui : le sens de sa façade, celui de son fond, et la moitié de ses côtés.
        // Une église, un four, un grenier ou un moulin s'ouvre d'un côté : rien ne s'installe devant.
        const float PARVIS = 4.5f;
        static bool Ouvre(OuvrageDuSite o) => o.Sorte == "eglise" || o.Sorte == "four" || o.Sorte == "grenier" || o.Sorte == "moulin";
        static (float2 x, float2 z, float2 demi) Assiette(OuvrageDuSite o)
        {
            math.sincos(math.radians(o.Cap), out float si, out float co); return (new float2(co, -si), new float2(si, co), o.Sorte == "eglise" ? new float2(5.5f, o.Travees * 1.5f + 4) : o.Sorte == "clocher" ? new float2(o.Travees * 0.75f + 1) : o.Sorte == "moulin" ? new float2(6.5f, 6.5f) : o.Sorte == "grenier" ? new float2(3.3f, 4.2f) : o.Sorte == "four" ? new float2(3.1f, 2.4f) : new float2(1.6f, 1.6f));
        }
        // D'où l'on vient à lui : devant sa porte, ou de n'importe quel côté d'un puits ; et à quelle distance de là chercher un sol où marcher.
        public static (float2 ou, float autour) Abord(OuvrageDuSite o) { var (_, z, demi) = Assiette(o); return Ouvre(o) ? (P(o.Milieu) - z * (demi.y + 1.2f), 2.5f) : (P(o.Milieu), 5); }

        // Derrière un mur debout, depuis son contour, la bande où rien ne s'installe : ses défenseurs y courent d'un pan à l'autre, et `sim/place.py` y fait passer les troupes.
        public const float COULOIR = 8.6f;
        public const float RIVE = 7.5f;                                 // ce que la berge garde : la rivière monte

        static float2 P(UnityEngine.Vector2 v) => new float2(v.x, v.y);
        static float2 P(UnityEngine.Vector3 v) => new float2(v.x, v.y);

        public int2 Coin => coin; public int2 Cote => cote;
        public (float2 bas, float2 haut) Bornes => (coin, coin + cote);
        public byte Case(int rang) => cases[rang]; // par rangées, d'un mètre en un mètre depuis `Coin`
        public bool Libre(float2 p) { int2 c = (int2)math.floor(p) - coin; return math.all(c >= 0) && math.all(c < cote) && cases[c.y * cote.x + c.x] == RIEN; }

        // Tout un rectangle est libre. Son devant part de `o` le long de `u` ; son fond est à la gauche de `u`.
        public bool Tout(float2 o, float2 u, float x0, float x1, float z0, float z1)
        {
            float2 v = new float2(-u.y, u.x); int nx = (int)math.ceil(x1 - x0), nz = (int)math.ceil(z1 - z0);
            for (int j = 0; j <= nz; j++) for (int i = 0; i <= nx; i++) if (!Libre(o + u * math.lerp(x0, x1, nx == 0 ? 0 : i / (float)nx) + v * math.lerp(z0, z1, nz == 0 ? 0 : j / (float)nz))) return false;
            return true;
        }

        void Prendre(float2 bas, float2 haut, byte quoi, Func<float2, bool> dedans)
        {
            int2 a = math.max((int2)math.floor(bas) - coin, 0), b = math.min((int2)math.ceil(haut) - coin, cote - 1);
            for (int j = a.y; j <= b.y; j++) for (int i = a.x; i <= b.x; i++) if (cases[j * cote.x + i] < quoi && dedans(coin + new float2(i, j) + 0.5f)) cases[j * cote.x + i] = quoi;
        }
        public void Fermer(float2 p, float r, byte quoi = BORD) => Prendre(p - r, p + r, quoi, q => math.distance(p, q) < r);
        void Bande(float2 a, float2 b, float r, byte quoi = BORD) { float2 e = b - a; float l2 = math.max(1e-6f, math.lengthsq(e)); Prendre(math.min(a, b) - r, math.max(a, b) + r, quoi, q => math.distance(q, a + e * math.saturate(math.dot(q - a, e) / l2)) < r); }
        public void Cadre(float2 o, float2 u, float x0, float x1, float z0, float z1, byte quoi = BORD)
        {
            float2 v = new float2(-u.y, u.x), a = o + u * x0 + v * z0, b = o + u * x1 + v * z0, c = o + u * x0 + v * z1, d = o + u * x1 + v * z1;
            Prendre(math.min(math.min(a, b), math.min(c, d)), math.max(math.max(a, b), math.max(c, d)), quoi, q => { float x = math.dot(q - o, u), z = math.dot(q - o, v); return x > x0 && x < x1 && z > z0 && z < z1; });
        }
        void Contour(UnityEngine.Vector2[] contour, float marge, byte quoi = BORD)
        {
            var c = contour.Select(P).ToArray(); float2 bas = c.Aggregate(math.min) - marge, haut = c.Aggregate(math.max) + marge; Prendre(bas, haut, quoi, q => Dedans(c, q) || Loin(c, q) < marge);
        }
        public static bool Dedans(float2[] c, float2 p) { bool d = false; for (int i = 0, j = c.Length - 1; i < c.Length; j = i++) if (c[i].y > p.y != c[j].y > p.y && p.x < (c[j].x - c[i].x) * (p.y - c[i].y) / (c[j].y - c[i].y) + c[i].x) d = !d; return d; }
        static float Loin(float2[] c, float2 p) { float m = 1e9f; for (int i = 0, j = c.Length - 1; i < c.Length; j = i++) { float2 e = c[i] - c[j]; m = math.min(m, math.distance(p, c[j] + e * math.saturate(math.dot(p - c[j], e) / math.lengthsq(e)))); } return m; }

        float Point(int i, int j) => site.Hauteurs[math.clamp(j, 0, site.Cote - 1) * site.Cote + math.clamp(i, 0, site.Cote - 1)];
        // Le relief servi, entre ses points.
        public float Hauteur(float2 p) { float2 g = (p - P(site.Coin)) / site.Pas, f = math.frac(g); int2 i = (int2)math.floor(g); return math.lerp(math.lerp(Point(i.x, i.y), Point(i.x + 1, i.y), f.x), math.lerp(Point(i.x, i.y + 1), Point(i.x + 1, i.y + 1), f.x), f.y); }
        public float Pente(float2 p) { const float d = 2.5f; return math.length(new float2(Hauteur(p + new float2(d, 0)) - Hauteur(p - new float2(d, 0)), Hauteur(p + new float2(0, d)) - Hauteur(p - new float2(0, d)))) / (2 * d); }
        float Bois(float2 p) { int n = site.Couvert.Length; int2 i = (int2)math.floor((p - P(site.Coin)) / site.PasDuCouvert); return math.any(i < 0) || math.any(i >= n) ? 0 : (site.Couvert[i.y][i.x] - '0') / 9f; }
    }
}
