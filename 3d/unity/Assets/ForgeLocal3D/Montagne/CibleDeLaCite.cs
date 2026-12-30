using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Ce que le joueur montre du doigt dans la cité : une maison, un lot, le château, les murs ; et le trait qui l'entoure.
    public sealed partial class CiteDeMontagne
    {
        // Le lot de cette maison telle qu'elle est debout ; nul si personne n'y habite.
        public LotDuSite MaisonSur(int lot) => debout.TryGetValue(lot, out var l) ? l : null;
        public bool Suspendu => saison != null && saison.Date != null && saison.Vitesse == 0; // le temps du monde ne court pas

        // Ce que montre un rayon : le premier bâtiment qu'il touche, une maison, un chantier, le château, les murs ; sinon le lot, ou la
        // cour du château, où il touche le sol. Nul si rien ne s'y bâtit. `mur` : à combien de mètres le regard s'arrête, qui passe entre les
        // bois d'un chantier et sous un étage en encorbellement. `commun` : le nom du bâtiment de tous qu'il touche d'abord, église, halle
        // ou puits : il ne se choisit pas, et cache ce qu'il a derrière lui.
        public (string ouvrage, int lot)? Viser(Ray rayon, Vector3? sol) => Viser(rayon, sol, out _, out _);
        public (string ouvrage, int lot)? Viser(Ray rayon, Vector3? sol, out float mur) => Viser(rayon, sol, out mur, out _);
        public (string ouvrage, int lot)? Viser(Ray rayon, Vector3? sol, out float mur, out string commun)
        {
            mur = sol.HasValue ? Vector3.Distance(rayon.origin, sol.Value) : float.MaxValue; float pres = mur; (string, int)? vise = null; commun = null;
            foreach (var b in ville.Batiments)
            {
                if (b.ouvrage == null && b.commun == null || b.objet == null || !b.objet.activeSelf) continue;
                var t = b.objet.transform; float3 o = t.InverseTransformPoint(rayon.origin), d = t.InverseTransformVector(rayon.direction); float entree = Entree(b.maison.emprise, -3, b.maison.hauteurDuFaite, o, d);
                if (entree < pres) { pres = entree; commun = b.commun; vise = commun != null ? ((string, int)?)null : (b.ouvrage, b.lot); } if (entree < mur && !b.aJour) mur = math.min(mur, Arret(b.maison, o, d));
            }
            if (vise != null || commun != null || !sol.HasValue) return vise;
            var p = new Vector2(sol.Value.x, sol.Value.z); foreach (var c in Site.Communs) if (OBJETS.Contains(c.Sorte) && Vector2.Distance(c.Milieu, p) < AUTOUR_D_UN_OBJET) { commun = c.Nom; return null; }
            foreach (var l in Site.Lots) { Vector2 q = p - l.A; float x = Vector2.Dot(q, l.Vers), z = Vector2.Dot(q, l.VersLeFond); if (x >= 0 && x <= l.Largeur && z >= 0 && z <= l.Fond && (l.Quartier != "village" || Site.Parties.Contains("village"))) return (ClientCite.MAISON, l.Rang); }
            foreach (var t in Site.Terrasses) if (t.Niveau == Site.NiveauDeLaForteresse && Dedans(t.Contour, p)) return (ClientCite.FORTERESSE, -1);
            return null;
        }
        const float AUTOUR_D_UN_OBJET = 2; // en mètres : à quoi se voit qu'on montre un puits, une fontaine ou une croix
        // Où un rayon entre dans une boîte posée au sol (x0, z0, x1, z1), dans son repère ; `MaxValue` s'il la manque.
        static float Entree(float4 e, float bas, float haut, float3 o, float3 d)
        {
            float3 un = (new float3(e.x, bas, e.y) - o) / d, deux = (new float3(e.z, haut, e.w) - o) / d; float entree = math.cmax(math.min(un, deux)), sortie = math.cmin(math.max(un, deux)); return entree >= sortie || sortie <= 0 ? float.MaxValue : entree;
        }
        // Où le regard s'arrête contre un bâtiment, dans son repère : ses murs, et ce qu'il avance au-dessus de la tête des passants.
        public static float Arret(MaisonComposee m, float3 o, float3 d)
        {
            if (m.pleins == null) return Entree(m.emprise, -3, m.hauteurDuFaite, o, d); float passage = math.min(KitDeMontagne.RDC, m.hauteurDuFaite), arret = m.hauteurDuFaite > passage ? Entree(m.emprise, passage, m.hauteurDuFaite, o, d) : float.MaxValue;
            foreach (var q in m.pleins) arret = math.min(arret, Entree(q, -3, passage, o, d)); return arret;
        }
        static bool Dedans(Vector2[] c, Vector2 p) { bool d = false; for (int i = 0, j = c.Length - 1; i < c.Length; j = i++) if (c[i].y > p.y != c[j].y > p.y && p.x < (c[j].x - c[i].x) * (p.y - c[i].y) / (c[j].y - c[i].y) + c[i].x) d = !d; return d; }

        // Les traits qui montrent une cible au sol : le lot et sa maison ; du château et des murs, ce que l'étape suivante bâtirait, et ce
        // qui se tient quand il ne reste rien à bâtir ; de leur réparation, les pans et les portes abîmés.
        public List<Vector2[]> Contours(string ouvrage, int lot)
        {
            var traits = new List<Vector2[]>();
            if (ouvrage == ClientCite.MAISON)
            {
                var l = Site.Lots[lot]; Vector2 v = l.VersLeFond; traits.Add(new[] { l.A, l.B, l.B + v * l.Fond, l.A + v * l.Fond, l.A }); traits.Add(new[] { l.A + v * l.Profondeur, l.B + v * l.Profondeur }); return traits;
            }
            if (ouvrage == ClientCite.ENCEINTE)
            {
                if (EtapeDeLEnceinte >= Site.Enceintes.Count) traits.Add(Site.Enceintes[EtapeDeLEnceinte - 1].Contour); else foreach (var (a, b) in PansNeufs(Site, EtapeDeLEnceinte + 1)) traits.Add(new[] { new Vector2(a.x, a.y), new Vector2(b.x, b.y) });
                return traits;
            }
            if (ouvrage == ClientCite.REPARATION)
            {
                foreach (var d in Etat.Degats) { if (d.A is (double, double) a && d.B is (double, double) b) traits.Add(new[] { new Vector2((float)a.Item1, (float)a.Item2), new Vector2((float)b.Item1, (float)b.Item2) }); else traits.Add(Cerne(new Vector2((float)d.X, (float)d.Y))); }
                return traits;
            }
            bool reste = Site.Ouvrages.Any(g => g.Etape == EtapeDeLaForteresse + 1);
            foreach (var g in Site.Ouvrages)
            {
                if (reste ? g.Etape != EtapeDeLaForteresse + 1 : !g.Tient(EtapeDeLaForteresse)) continue; if (g.Points != null) { traits.Add(g.Points); continue; }
                float2 demi = Demi(g); math.sincos(math.radians(g.Cap), out float s, out float c); Vector2 x = new Vector2(c, -s) * demi.x, z = new Vector2(s, c) * demi.y, o = g.Milieu; traits.Add(new[] { o - x - z, o + x - z, o + x + z, o - x + z, o - x - z });
            }
            return traits;
        }

        // Où se tient un point d'eau : un puits qu'on a creusé, sur son lot ; un commun, à sa place ; la rivière, là où elle passe au plus près du bourg.
        public Vector2 PointDEau(string nom, int lot)
        {
            if (lot >= 0) return PuitsDuLot(Site.Lots[lot]).Milieu; var commun = Site.Communs.Find(c => c.Nom == nom); return commun != null ? commun.Milieu : Site.Eau.Select(e => new Vector2(e.x, e.y)).OrderBy(e => e.sqrMagnitude).First();
        }

        // La rue la plus proche d'un point : où se tenir au milieu de sa chaussée, et le cap qui la regarde en long, dans le sens le plus proche de celui qu'on avait.
        public static (Vector2 ou, float cap) DansLaRue(SiteLu site, Vector2 p, float cap)
        {
            float pres = float.MaxValue; Vector2 ou = p, vers = default;
            foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++)
            {
                Vector2 a = r.Axe[i], d = (Vector2)r.Axe[i + 1] - a; if (d == Vector2.zero) continue; var q = a + d * Mathf.Clamp01(Vector2.Dot(p - a, d) / d.sqrMagnitude); float loin = (q - p).sqrMagnitude; if (loin < pres) { pres = loin; ou = q; vers = d; }
            }
            if (vers == Vector2.zero) return (p, cap); float suit = Mathf.Atan2(vers.x, vers.y) * Mathf.Rad2Deg; return (ou, Mathf.Repeat(Mathf.Abs(Mathf.DeltaAngle(cap, suit)) <= 90 ? suit : suit + 180, 360));
        }

        // Le trait qui montre un lieu sans murs à lui.
        public static Vector2[] Cerne(Vector2 ou)
        {
            const int COTES = 32; const float AUTOUR = 9; return Enumerable.Range(0, COTES + 1).Select(k => ou + new Vector2(Mathf.Cos(k * 2 * Mathf.PI / COTES), Mathf.Sin(k * 2 * Mathf.PI / COTES)) * AUTOUR).ToArray();
        }

        // Les traits qui montrent ce que dit un avis : les maisons que le feu a prises, ou le point d'eau d'où la fièvre est partie.
        public List<Vector2[]> Contours(AvisLu a) => a.Sorte == ClientQuartiers.FEU ? a.Lots.SelectMany(lot => Contours(ClientCite.MAISON, lot)).ToList() : new List<Vector2[]> { Cerne(PointDEau(a.Nom, a.Lots.Count > 0 ? a.Lots[0] : -1)) };

        // Le cap d'où voir ce que dit un avis : la première maison que le feu a prise, depuis sa rue, sans que ses voisines la cachent. Un
        // point d'eau se voit de partout.
        public float? Face(AvisLu a) { if (a.Sorte != ClientQuartiers.FEU || a.Lots.Count == 0) return null; var v = Site.Lots[a.Lots[0]].VersLeFond; return Mathf.Atan2(v.x, v.y) * Mathf.Rad2Deg; }

        // La demi-largeur et la demi-profondeur d'un ouvrage du château, d'après sa sorte et ses mesures.
        static float2 Demi(OuvrageDuSite g)
        {
            float w = g.Travees * KitDeMontagne.TRAVEE / 2;
            switch (g.Sorte)
            {
                case "logis": return new float2(w, 3.75f);
                case "chapelle": return new float2(3.75f, g.Travees * 1.5f + 1.45f);
                case "porte": return new float2(g.Flanquee ? 5.35f + Ouvrages.RAYON_DE_TOUR : 3.75f, 3);
                case "tour_ronde": return Ouvrages.RAYON_DE_TOUR;
                case "grosse_tour": return Ouvrages.RAYON_DE_GROSSE_TOUR;
                case "pont": return new float2(g.Arches * Ouvrages.ARCHE / 2, 2.4f);
                default: return w;
            }
        }
    }
}
