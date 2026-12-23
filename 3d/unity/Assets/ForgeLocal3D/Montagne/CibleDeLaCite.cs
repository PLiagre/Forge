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
        // bois d'un chantier et sous un étage en encorbellement.
        public (string ouvrage, int lot)? Viser(Ray rayon, Vector3? sol) => Viser(rayon, sol, out _);
        public (string ouvrage, int lot)? Viser(Ray rayon, Vector3? sol, out float mur)
        {
            mur = sol.HasValue ? Vector3.Distance(rayon.origin, sol.Value) : float.MaxValue; float pres = mur; (string, int)? vise = null;
            foreach (var b in ville.Batiments)
            {
                if (b.ouvrage == null || b.objet == null || !b.objet.activeSelf) continue;
                var t = b.objet.transform; float3 o = t.InverseTransformPoint(rayon.origin), d = t.InverseTransformVector(rayon.direction); float entree = Entree(b.maison.emprise, -3, b.maison.hauteurDuFaite, o, d);
                if (entree < pres) { pres = entree; vise = (b.ouvrage, b.lot); } if (entree < mur && !b.aJour) mur = math.min(mur, Arret(b.maison, o, d));
            }
            if (vise != null || !sol.HasValue) return vise;
            var p = new Vector2(sol.Value.x, sol.Value.z);
            foreach (var l in Site.Lots) { Vector2 q = p - l.A; float x = Vector2.Dot(q, l.Vers), z = Vector2.Dot(q, l.VersLeFond); if (x >= 0 && x <= l.Largeur && z >= 0 && z <= l.Fond && (l.Quartier != "village" || Site.Parties.Contains("village"))) return (ClientCite.MAISON, l.Rang); }
            foreach (var t in Site.Terrasses) if (t.Niveau == Site.NiveauDeLaForteresse && Dedans(t.Contour, p)) return (ClientCite.FORTERESSE, -1);
            return null;
        }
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
        // qui se tient quand il ne reste rien à bâtir.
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
            bool reste = Site.Ouvrages.Any(g => g.Etape == EtapeDeLaForteresse + 1);
            foreach (var g in Site.Ouvrages)
            {
                if (reste ? g.Etape != EtapeDeLaForteresse + 1 : !g.Tient(EtapeDeLaForteresse)) continue; if (g.Points != null) { traits.Add(g.Points); continue; }
                float2 demi = Demi(g); math.sincos(math.radians(g.Cap), out float s, out float c); Vector2 x = new Vector2(c, -s) * demi.x, z = new Vector2(s, c) * demi.y, o = g.Milieu; traits.Add(new[] { o - x - z, o + x - z, o + x + z, o - x + z, o - x - z });
            }
            return traits;
        }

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
