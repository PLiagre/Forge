using System.Collections.Generic;
using System.Linq;
using Unity.Mathematics;

namespace Forge.Montagne
{
    // Où passent et où s'arrêtent les charrettes : au bord d'une rue, à deux pas de la porte où elles livrent, sans barrer celle de personne.
    public sealed partial class LieuxDeLaCite
    {
        List<float2> seuils; // tout ce par quoi l'on entre : une charrette à l'arrêt ne s'y met pas devant

        // Ferme aux charrettes ce qui est dressé, et la place de qui se tient quelque part pour un moment : un marchand, un ouvrier, un
        // mendiant. Ceux qui causent se rangent ; on les évite quand on le peut. `buts` : où toute la ville va à pied ; on ne s'arrête pas en
        // travers de ce chemin.
        public void OuvrirAuxCharrettes(IReadOnlyList<VoiesDeLaCite.Champ> buts)
        {
            const float TENU = 0.35f; var tout = new List<Emprise>(murs); var groupes = new List<float2>(causes); groupes.AddRange(jeux); groupes.AddRange(Chalands.Concat(Devantures.Values).Select(h => h.ou.xz));
            foreach (var h in new[] { Etals, Etalages, Bancs, Aumones, Planches, Public, Lavoirs, Besognes, Puits }.Concat(Communs.Values).SelectMany(l => l).Concat(Chantiers.SelectMany(c => c.postes.Concat(c.tas)))) if (!h.dedans) tout.Add(new Emprise { origine = h.ou.xz, sens = new float2(1, 0), bornes = new float4(-TENU, -TENU, TENU, TENU) });
            seuils = Seuils.Values.Select(s => s.pied).Concat(Communs.Values.SelectMany(l => l).Concat(Eglises).Where(h => h.dedans).Select(h => h.abord)).ToList();
            // Les grandes rues, la place, et le bout de chaque route.
            var voies = new List<(float2, float2)>(); foreach (var r in site.Rues) if (r.Sorte == "principale") for (int i = 0; i + 1 < r.Axe.Length; i++) voies.Add((P(r.Axe[i]), P(r.Axe[i + 1]))); foreach (var h in Sorties) { math.sincos(h.cap, out float s, out float c); voies.Add((h.abord, h.abord - new float2(s, c) * 8)); }
            Voies.OuvrirAuxCharrettes(tout, groupes, voies); Voies.Frequenter(buts, Seuils.Values.Select(s => s.pied));
        }

        // Par où une charrette arrive d'une route, ou s'y en va : sur l'axe, au dernier endroit d'où l'on nous voit encore et où elle tient.
        public bool Bout(Halte route, bool part, out Quai q)
        {
            math.sincos(route.cap, out float s, out float c); var sens = new float2(s, c); q = default; for (float d = 0; d < 24; d += 0.5f) { q = new Quai { ou = route.abord - sens * d, sens = part ? sens : -sens }; if (Voies.Tient(q.ou, q.sens)) return true; } return false;
        }

        // Ce qui reste de libre d'un côté d'un attelage à l'arrêt, de l'essieu à la tête de la bête.
        float Reste(float2 ou, float2 cote, float2 sens)
        {
            float r = 3; foreach (float x in new[] { -1f, 0.5f, 2f, 3.5f }) for (float w = 0.25f; w <= r; w += 0.25f) if (!Voies.Libre(ou + sens * x + cote * (Attelage.DEMI + w))) { r = w - 0.25f; break; } return r;
        }

        // Où s'arrêter pour servir l'une de ces portes, et le prix de chaque place, en mètres : à un pas d'elle, le long de la rue, en laissant
        // passer les autres. On ne retient que celles d'où le meneur va à la porte, et d'où l'on repart, au plus deux par côté d'où l'on peut
        // venir ; à côté d'une place d'où l'on ne repart pas, on n'essaie pas.
        const int ASSEZ = 2, COTES = 4, COUPS = 32; const float VOISINE = 3.5f, PASSAGE = 50; // ce que vaut un mètre pris à tous ceux qui passent
        public List<Place> Quais(IReadOnlyList<Halte> portes, float portee)
        {
            var bons = new List<Place>(); var non = new List<Quai>(); var pris = new int[COTES]; int coups = 0;
            foreach (var (quai, prix) in Places(portes[portes.Count / 2].abord, portee))
            {
                int cote = (int)math.round(Cap(quai.sens) / (2 * math.PI) * COTES + COTES) % COTES; if (pris[cote] == ASSEZ || non.Any(p => math.distance(p.ou, quai.ou) < VOISINE && math.dot(p.sens, quai.sens) > 0.7f)) continue; var place = Servir(quai, prix, portes); if (place == null) continue; if (coups++ == COUPS) break;
                if (Voies.Passe(quai)) { pris[cote]++; bons.Add(place); } else non.Add(quai);
            }
            return bons;
        }
        // De la tête de la bête au cul de la charrette, du côté libre, puis de là à la porte la plus proche ; nul si l'on n'y va pas à pied.
        const float RECUL = 0.42f, LARGE = 30, PORTE = 6; // ce qu'il y a entre le cul d'une charrette et qui la vide ; ce qu'il marche au plus, une charge sur l'épaule ; ce que vaut un mètre de plus à refaire à chaque charge
        Place Servir(Quai q, float prix, IReadOnlyList<Halte> portes)
        {
            float2 Ici(float devant, float gauche) => q.ou + q.sens * devant + Attelage.Gauche(q.sens) * gauche; float2 tete = Ici(Attelage.MENEUR.x, Attelage.MENEUR.y), cul = Ici(-Attelage.DERRIERE - RECUL, 0); if (!Voies.Libre(cul)) return null;
            var sert = Voies.Contourner(q, cul, portes, LARGE, out var porte); if (sert == null) return null; var derriere = new[] { new Halte { abord = cul } }; Chemin recule = null;
            foreach (var cote in new[] { Ici(Attelage.MENEUR.x, Attelage.DEMI + 0.4f), Ici(Attelage.DEVANT + 0.4f, 0.3f) }) if (Voies.Libre(cote) && Voies.Contourner(q, cote, derriere, LARGE, out _, new[] { Au(tete) }) is Chemin c && (recule == null || c.Longueur < recule.Longueur)) recule = c;
            return recule == null ? null : new Place { quai = q, prix = prix + sert.Longueur * PORTE, porte = porte, recule = recule, sert = sert };
        }
        List<(Quai quai, float prix)> Places(float2 abord, float portee)
        {
            var vus = new List<(float cout, Quai quai)>();
            void Voir(float2 ou, float2 sens)
            {
                var e = Attelage.Emprise(ou, sens); float d = e.Distance(abord); if (d < 0.5f || d > portee || !Voies.Tient(ou, sens)) return; foreach (var s in seuils) if (e.Distance(s) < 0.45f) return;
                float2 g = Attelage.Gauche(sens); vus.Add((math.abs(d - 1) + 1.5f * math.max(0, 2.3f - math.max(Reste(ou, g, sens), Reste(ou, -g, sens))) + PASSAGE * Voies.Foule(e), new Quai { ou = ou, sens = sens }));
            }
            foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++)
            {
                float2 a = P(r.Axe[i]), b = P(r.Axe[i + 1]), d = math.normalizesafe(b - a), g = Attelage.Gauche(d); float l = math.distance(a, b), t = math.dot(abord - a, d); if (math.abs(math.dot(abord - a, g)) > portee + 4 || t < -portee - 4 || t > l + portee + 4) continue;
                for (float s = math.max(0, math.floor(t - portee - 4)); s <= math.min(l, t + portee + 4); s += 1) for (float c = 0; c <= r.LargeurM / 2 - 0.9f; c += 0.4f) foreach (float cote in c > 0 ? new[] { c, -c } : new[] { 0f }) { float2 p = a + d * s + g * cote; Voir(p, d); Voir(p, -d); }
            }
            var place = site.Place.Select(P).ToArray(); if (place.Length > 2) for (float y = -portee - 3; y <= portee + 3; y += 1.5f) for (float x = -portee - 3; x <= portee + 3; x += 1.5f) { float2 p = abord + new float2(x, y); if (Voies.Aise(p) > Attelage.DEMI && Dedans(place, p)) for (int k = 0; k < 12; k++) { math.sincos(k * math.PI / 6, out float s, out float c); Voir(p, new float2(c, s)); } }
            var pris = new List<(Quai quai, float prix)>(); foreach (var (cout, q) in vus.OrderBy(v => v.cout)) { if (pris.Count >= 200) break; if (pris.All(p => math.distance(p.quai.ou, q.ou) > 1.6f || math.dot(p.quai.sens, q.sens) < 0.8f)) pris.Add((q, cout * 4)); } return pris;
        }
    }
}
